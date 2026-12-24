"""Tests for KB Assistant Live's harness side (live_api.py): no network, no keys.

    .venv/bin/python -m pytest core/harness/live_api_tests.py
"""
import asyncio
import json
import time
import types

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from . import live_api


def test_token_verifies_with_livekit_sdk():
    api = pytest.importorskip("livekit.api")
    tok = live_api.mint_token(
        "APIkey", "s" * 43, identity="kb-user-1", name="maintainer", room="kb-harness-abc",
        attributes={"kb.mode": "chat", "kb.session_id": "sid1"},
        dispatch_metadata=json.dumps({"mode": "chat", "session_id": "sid1"}),
    )
    claims = api.TokenVerifier("APIkey", "s" * 43).verify(tok)
    assert claims.identity == "kb-user-1"
    assert claims.video.room == "kb-harness-abc" and claims.video.room_join
    assert claims.video.can_update_own_metadata
    assert claims.attributes == {"kb.mode": "chat", "kb.session_id": "sid1"}
    assert claims.room_config.agents[0].agent_name == live_api.AGENT_NAME
    with pytest.raises(Exception):
        api.TokenVerifier("APIkey", "x" * 43).verify(tok)


def test_spoken_brief():
    b = live_api.spoken_brief
    assert b("I fixed the bug in `server.py`. Tests pass. Also more. And more.\n\n## Details") == \
        "I fixed the bug in server.py. Tests pass. Also more."
    assert b("## Heading\n\n- list\n\nVersion 2.5 is out! Is it good? Yes. No.") == "Version 2.5 is out! Is it good? Yes."
    assert b("") == ""


def test_first_ack_skips_harness_notes():
    buf = {"narration": [{"text": "⚠ Parallel clash: x"}, {"text": "Checking the logs now.\n\nmore"}]}
    assert live_api.first_ack(buf) == "Checking the logs now."
    assert live_api.first_ack({}) == ""


class FakeStore:
    def __init__(self):
        self.sessions = {"s1": {"id": "s1"}}
        self.messages = []

    def get_session(self, sid):
        return self.sessions.get(sid)

    def add(self, role, content, meta=None):
        msg = {"id": len(self.messages) + 1, "role": role, "content": content, "meta": meta or {}}
        self.messages.append(msg)
        return msg

    def first_message_after(self, sid, after_id, role):
        return next((m for m in self.messages if m["id"] > after_id and m["role"] == role), None)


class FakeHub:
    """start_turn runs a short fake turn: narration (the ack), then a final reply."""

    def __init__(self, store, reply="Done. I updated the file.\n\nDetails here.", busy=0.0):
        self.store, self.reply = store, reply
        self.busy_until = time.monotonic() + busy  # another turn runs in the chat until then
        self.active_tasks, self.active_buffers, self.prompts, self.forced = {}, {}, [], []
        self._wake: dict[str, asyncio.Event] = {}

    def wake_event(self, sid):
        return self._wake.setdefault(sid, asyncio.Event())

    def notify(self, sid):
        ev = self._wake.get(sid)
        if ev is not None:
            ev.set()

    def is_running(self, sid):
        t = self.active_tasks.get(sid)
        return time.monotonic() < self.busy_until or (t is not None and not t.done())

    async def start_turn(self, sid, prompt, voice=False, force=False):
        assert voice is True
        if self.is_running(sid):
            if not force:
                raise HTTPException(status_code=409, detail="busy")
            self.forced.append(prompt)  # the real hub cancels the running turn here
            self.busy_until = 0.0
            old = self.active_tasks.get(sid)
            if old and not old.done():
                old.cancel()
        self.prompts.append(prompt)
        user = self.store.add("user", prompt)
        buf = self.active_buffers[sid] = {"narration": []}

        async def run():
            await asyncio.sleep(0.05)
            buf["narration"].append({"text": "Let me look at that file."})
            self.notify(sid)
            await asyncio.sleep(0.6)
            self.store.add("assistant", self.reply)
            self.notify(sid)

        self.active_tasks[sid] = asyncio.create_task(run())
        return user


def make_client(tmp_path, hub=None, store=None):
    store = store or FakeStore()
    hub = hub or FakeHub(store)
    cfg = types.SimpleNamespace(config_dir=tmp_path, data={"auth": {}}, save=lambda: None)

    def require_auth(request, auth_cfg, check_csrf=False):
        if request.headers.get("x-test-auth") != "1":
            raise HTTPException(status_code=401, detail="no")

    app = FastAPI()
    live = live_api.register(app, cfg, hub, store, require_auth)
    live.worker.token = "worker-secret"
    client = TestClient(app, client=("127.0.0.1", 50000))
    client.live = live
    return client, hub, store, cfg


def fake_build(monkeypatch, **values):
    from .livekit_agent.config import Config

    cfg = Config(local_api_key="kblocalkey", local_api_secret="l" * 43, **values)
    monkeypatch.setattr(live_api, "_build", lambda path=None: (cfg, None, cfg.missing()))
    return cfg


def test_endpoints_need_auth(tmp_path):
    client, *_ = make_client(tmp_path)
    assert client.get("/api/livekit/status").status_code == 401
    assert client.post("/api/livekit/session", json={"mode": "chat"}).status_code == 401
    assert client.post("/api/settings/launch", json={"mode": "auto"}).status_code == 401


def test_voice_history_endpoints(tmp_path, monkeypatch):
    from .livekit_agent import history

    monkeypatch.setenv("KB_VOICE_HISTORY", str(tmp_path / "voice_history.json"))
    client, *_ = make_client(tmp_path)
    assert client.get("/api/livekit/history").status_code == 401
    assert client.delete("/api/livekit/history").status_code == 401
    h = {"x-test-auth": "1"}
    assert client.get("/api/livekit/history", headers=h).json() == {"exchanges": []}
    history.record("t1", "what time is it in Tokyo", "It's 9 in the morning.", "general")
    got = client.get("/api/livekit/history", headers=h).json()["exchanges"]
    assert [(x["you"], x["hermes"], x["route"]) for x in got] == [("what time is it in Tokyo", "It's 9 in the morning.", "general")]
    assert client.delete("/api/livekit/history", headers=h).json() == {"exchanges": []}
    assert history.load() == []


def test_launch_defaults(tmp_path):
    client, _, _, cfg = make_client(tmp_path)
    h = {"x-test-auth": "1"}
    assert client.get("/api/settings/launch", headers=h).json()["launch"] == live_api.DEFAULT_LAUNCH
    r = client.post("/api/settings/launch", headers=h, json={"adapter": "claude", "model": "opus", "mode": "auto"})
    assert r.json()["launch"] == {"adapter": "claude", "model": "opus", "mode": "auto"}
    assert cfg.data["launch"]["mode"] == "auto"
    assert client.post("/api/settings/launch", headers=h, json={"mode": "yolo"}).status_code == 422
    assert client.post("/api/settings/launch", headers=h, json={"adapter": "a b", "mode": "edit"}).status_code == 400


def test_choosing_an_engine_saves_it_and_starts_it(tmp_path, monkeypatch):
    client, _, _, cfg = make_client(tmp_path)
    started = []
    monkeypatch.setattr(client.live, "activate_soon", lambda: started.append(client.live.engine()))
    monkeypatch.setattr(client.live, "status", lambda: {"engine": client.live.engine()})
    assert client.live.engine() == "local" and not client.live.chosen()
    r = client.post("/api/livekit/settings", headers={"x-test-auth": "1"}, json={"engine": "cloud"})
    assert r.status_code == 200 and r.json()["engine"] == "cloud"
    assert cfg.data["livekit"]["engine"] == "cloud" and started == ["cloud"] and client.live.chosen()
    client.post("/api/livekit/settings", headers={"x-test-auth": "1"}, json={"general": True})
    assert cfg.data["livekit"]["general"] is True and started == ["cloud"]  # a setting, not a restart
    assert client.post("/api/livekit/settings", headers={"x-test-auth": "1"}, json={"engine": "nope"}).status_code == 422


def test_session_says_why_an_engine_cannot_start(tmp_path, monkeypatch):
    client, *_ = make_client(tmp_path)
    fake_build(monkeypatch)

    async def fail(engine=None):
        raise RuntimeError("Install the LiveKit server: brew install livekit")

    monkeypatch.setattr(client.live, "activate", fail)
    r = client.post("/api/livekit/session", headers={"x-test-auth": "1"}, json={})
    assert r.status_code == 503 and "brew install livekit" in r.json()["detail"]


def test_local_session_goes_through_the_harness_proxy(tmp_path, monkeypatch):
    api = pytest.importorskip("livekit.api")
    client, *_ = make_client(tmp_path)
    fake_build(monkeypatch, google_api_key="g")

    async def ok(engine=None):
        return None

    monkeypatch.setattr(client.live, "activate", ok)
    r = client.post("/api/livekit/session", headers={"x-test-auth": "1"}, json={"session_id": "s1", "general": True})
    body = r.json()
    assert r.status_code == 200 and body["proxy"] is True and body["url"] == "" and body["engine"] == "local"
    claims = api.TokenVerifier("kblocalkey", "l" * 43).verify(body["token"])
    # General questions are a cloud feature: never on for the local engine.
    assert claims.attributes == {"kb.session_id": "s1", "kb.general": "0"}
    assert json.loads(claims.room_config.agents[0].metadata)["engine"] == "local"
    assert client.post("/api/livekit/session", headers={"x-test-auth": "1"}, json={"session_id": "nope"}).status_code == 404


def test_cloud_session_tries_livekit_cloud_then_this_mac(tmp_path, monkeypatch):
    """Cloud = the same voice either way: a LiveKit Cloud room first, this Mac's server as the
    fallback route (a browser that can't reach LiveKit Cloud's media still gets the Cloud voice)."""
    api = pytest.importorskip("livekit.api")
    client, *_ = make_client(tmp_path)
    fake_build(monkeypatch, livekit_url="wss://x.livekit.cloud", api_key="APIcloud", api_secret="c" * 43,
               eleven_api_key="e", voice_id="v", google_api_key="g")

    async def ok(engine=None):
        return None

    monkeypatch.setattr(client.live, "activate", ok)
    up = {"cloud": True, "local": True}
    monkeypatch.setattr(client.live, "cloud_room_up", lambda: up["cloud"])
    monkeypatch.setattr(client.live, "local_up", lambda: up["local"])
    h = {"x-test-auth": "1"}
    body = client.post("/api/livekit/session", headers=h, json={"session_id": "s1", "engine": "cloud", "general": True}).json()
    assert [r["server"] for r in body["routes"]] == ["cloud", "local"] and body["engine"] == "cloud"
    assert body["routes"][0]["url"] == "wss://x.livekit.cloud" and body["routes"][1]["proxy"] is True
    for r, (key, secret) in zip(body["routes"], [("APIcloud", "c" * 43), ("kblocalkey", "l" * 43)]):
        claims = api.TokenVerifier(key, secret).verify(r["token"])
        assert claims.attributes == {"kb.session_id": "s1", "kb.general": "1"}
        assert json.loads(claims.room_config.agents[0].metadata)["engine"] == "cloud"  # same voice on both
    up["cloud"] = False
    body = client.post("/api/livekit/session", headers=h, json={"session_id": "s1", "engine": "cloud"}).json()
    assert [r["server"] for r in body["routes"]] == ["local"]
    # The engine in the request wins over the saved default (the page's one-tap swap).
    body = client.post("/api/livekit/session", headers=h, json={"engine": "local"}).json()
    assert body["engine"] == "local" and [r["server"] for r in body["routes"]] == ["local"]
    up["local"] = False
    r = client.post("/api/livekit/session", headers=h, json={"engine": "cloud"})
    assert r.status_code == 503


def test_bridge_lists_chats_for_the_worker_only(tmp_path):
    client, _, store, _ = make_client(tmp_path)
    store.list_sessions = lambda limit=80: [{"id": "s1", "title": "Shop build"}, {"id": "s2", "title": None}]
    assert client.get("/api/livekit/bridge/chats").status_code == 403
    r = client.get("/api/livekit/bridge/chats", headers={"x-kb-bridge": "worker-secret"})
    assert [(c["id"], c["title"]) for c in r.json()["chats"]] == [("s1", "Shop build"), ("s2", "")]


def test_signaling_proxy_refuses_when_local_server_is_not_running(tmp_path):
    from starlette.websockets import WebSocketDisconnect

    client, *_ = make_client(tmp_path)
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect("/lk/rtc?access_token=x"):
            pass
    assert exc.value.code == 4404


def test_bridge_rejects_bad_token_and_remote_hosts(tmp_path):
    client, *_ = make_client(tmp_path)
    body = {"session_id": "s1", "text": "hi"}
    assert client.post("/api/livekit/bridge/turn", json=body).status_code == 403
    assert client.post("/api/livekit/bridge/turn", json=body, headers={"x-kb-bridge": "guess"}).status_code == 403
    remote = TestClient(client.app, client=("100.64.0.9", 50000))
    assert remote.post("/api/livekit/bridge/turn", json=body, headers={"x-kb-bridge": "worker-secret"}).status_code == 403


def test_bridge_streams_ack_then_brief_and_saves_frame(tmp_path):
    client, hub, store, _ = make_client(tmp_path)
    jpeg = b"\xff\xd8\xff\xe0" + b"0" * 100
    import base64
    r = client.post(
        "/api/livekit/bridge/turn",
        headers={"x-kb-bridge": "worker-secret"},
        json={"session_id": "s1", "text": "fix the file", "frame_b64": base64.b64encode(jpeg).decode()},
    )
    assert r.status_code == 200
    events = [json.loads(x) for x in r.text.splitlines() if x.strip()]
    assert events[0] == {"type": "ack", "text": "Let me look at that file."}
    assert events[-1] == {"type": "reply", "text": "Done. I updated the file."}
    prompt = hub.prompts[0]
    assert prompt.startswith("fix the file") and "[KB-HARNESS CAMERA]" in prompt
    frames = list((tmp_path / "live_frames").glob("*.jpg"))
    assert len(frames) == 1 and frames[0].read_bytes() == jpeg
    assert (frames[0].stat().st_mode & 0o777) == 0o600


def test_bridge_ack_wakes_from_hub_event_not_polling(tmp_path):
    client, hub, store, _ = make_client(tmp_path)

    async def run():
        gen = client.live.bridge_events("s1", "check the file")
        first = await gen.__anext__()
        first_at = time.monotonic()
        rest = [event async for event in gen]
        return first, rest, first_at

    started = time.monotonic()
    first, rest, first_at = asyncio.run(run())
    assert json.loads(first)["type"] == "ack"
    assert first_at - started < 0.25
    assert json.loads(rest[-1])["type"] == "reply"
    assert hub.prompts == ["check the file"]


def test_session_hub_wake_event_notifies_per_session():
    from .server import SessionHub

    hub = SessionHub.__new__(SessionHub)
    hub._session_events = {}
    ev = hub.wake_event("s1")
    assert not ev.is_set()
    hub.notify("s1")
    assert ev.is_set()
    assert not hub.wake_event("s2").is_set()


def test_bridge_ignores_non_jpeg_frames(tmp_path):
    client, hub, *_ = make_client(tmp_path)
    import base64
    client.post("/api/livekit/bridge/turn", headers={"x-kb-bridge": "worker-secret"},
                json={"session_id": "s1", "text": "hi", "frame_b64": base64.b64encode(b"GIF89a").decode()})
    assert "[KB-HARNESS CAMERA]" not in hub.prompts[0]


def test_bridge_interrupts_a_busy_chat(tmp_path):
    """A message spoken while the chat works interrupts it, like a typed message (not queued)."""
    store = FakeStore()
    hub = FakeHub(store, busy=0.8)
    client, *_ = make_client(tmp_path, hub=hub, store=store)
    r = client.post("/api/livekit/bridge/turn", headers={"x-kb-bridge": "worker-secret"},
                    json={"session_id": "s1", "text": "and also the weather"})
    events = [json.loads(x) for x in r.text.splitlines() if x.strip()]
    assert events[0] == {"type": "interrupting", "text": live_api.INTERRUPT_TEXT}
    assert hub.prompts == ["and also the weather"] and hub.forced == ["and also the weather"]
    assert events[-1] == {"type": "reply", "text": "Done. I updated the file."}


def test_interrupting_turn_is_sent_even_if_the_caller_leaves(tmp_path):
    store = FakeStore()
    hub = FakeHub(store, busy=0.5)
    client, *_ = make_client(tmp_path, hub=hub, store=store)

    async def run():
        gen = client.live.bridge_events("s1", "one more thing")
        first = await gen.__anext__()
        await gen.aclose()  # the call ended / the caller talked over it
        await asyncio.sleep(1.0)
        return json.loads(first)

    assert asyncio.run(run())["type"] == "interrupting"
    assert hub.prompts == ["one more thing"] and hub.forced == ["one more thing"]


def test_custom_voice_library_routes(tmp_path, monkeypatch):
    import wave
    monkeypatch.setenv("KB_CUSTOM_VOICE_DIR", str(tmp_path / "cv"))
    root = tmp_path / "cv" / "voices"
    for vid, name in [("wizard", "Wizard"), ("calm", "Calm")]:
        d = root / vid
        d.mkdir(parents=True)
        with wave.open(str(d / "ref.wav"), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000)
            w.writeframes(b"\x00\x00" * 24000)
        (d / "ref.txt").write_text("hello")
        (d / "meta.json").write_text(json.dumps({"id": vid, "name": name, "duration_s": 1.0}))
    client, *_ = make_client(tmp_path)
    h = {"x-test-auth": "1"}
    assert client.get("/api/livekit/custom-voice").status_code == 401
    assert client.post("/api/livekit/custom-voice/select", json={"voice_id": "wizard"}).status_code == 401
    st = client.get("/api/livekit/custom-voice", headers=h).json()
    assert [v["id"] for v in st["voices"]] == ["calm", "wizard"] and st["active_id"] == "calm"
    r = client.post("/api/livekit/custom-voice/select", headers=h, json={"voice_id": "wizard"})
    assert r.status_code == 200 and r.json()["active_id"] == "wizard"
    assert client.post("/api/livekit/custom-voice/select", headers=h, json={"voice_id": "nope"}).status_code == 404
    r = client.post("/api/livekit/custom-voice/rename", headers=h, json={"voice_id": "calm", "name": "Calm Deep"})
    assert {v["id"]: v["name"] for v in r.json()["voices"]}["calm"] == "Calm Deep"
    assert client.post("/api/livekit/custom-voice/rename", headers=h, json={"voice_id": "calm", "name": "  "}).status_code == 400
    d = client.delete("/api/livekit/custom-voice", headers=h, params={"voice_id": "wizard"}).json()
    assert d["active_id"] == "calm" and [v["id"] for v in d["voices"]] == ["calm"]


def test_clientlog_needs_auth_and_appends_privately(tmp_path):
    client, *_ = make_client(tmp_path)
    ev = {"events": [{"ev": "start", "ua": "test"}, {"ev": "mic", "ok": True}]}
    assert client.post("/api/livekit/clientlog", json=ev).status_code == 401
    assert client.post("/api/livekit/clientlog", headers={"x-test-auth": "1"}, json=ev).json() == {"ok": True}
    path = tmp_path / "logs" / "livekit_client.log"
    lines = [json.loads(x) for x in path.read_text().splitlines()]
    assert [x["ev"] for x in lines] == ["start", "mic"] and (path.stat().st_mode & 0o777) == 0o600


def test_greeting_settings_and_disk_cache(tmp_path, monkeypatch):
    import os
    import wave
    from .livekit_agent import custom_voice

    monkeypatch.setenv("KB_CUSTOM_VOICE_DIR", str(tmp_path / "cv"))
    vdir = tmp_path / "cv" / "voices" / "wizard"
    vdir.mkdir(parents=True)
    ref_wav = vdir / "ref.wav"
    with wave.open(str(ref_wav), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000)
        w.writeframes(b"\x01\x00" * 24000)
    (vdir / "ref.txt").write_text("hello")
    (vdir / "meta.json").write_text(json.dumps({"id": "wizard", "name": "Wizard", "duration_s": 1.0}))

    # Fake MLX synthesis so the test runs without touching GPU/weights
    calls = []
    def fake_synth(text, *, voice_id=None, steps=custom_voice.DEFAULT_STEPS, speed=1.0, use_cache=True):
        calls.append(text)
        pcm = b"\x02\x00" * 1200
        if use_cache:
            info = custom_voice._cache_entry_path(text, voice_id=voice_id, steps=steps, speed=speed)
            if info:
                custom_voice._write_cache_pcm(info[0], info[1], info[2], steps, speed, pcm)
        return pcm, custom_voice.SAMPLE_RATE

    monkeypatch.setattr(custom_voice, "is_available", lambda: True)
    monkeypatch.setattr(custom_voice, "_synthesize_pcm_impl", fake_synth)

    client, *_ = make_client(tmp_path)
    h = {"x-test-auth": "1"}
    st0 = client.get("/api/livekit/status", headers=h).json()
    assert st0["greeting_enabled"] is True and st0["greeting_text"] == live_api.DEFAULT_GREETING
    assert st0["greeting_cached"] is False

    # Save custom greeting + prewarm -> cached on disk and instant on second lookup
    st1 = client.post("/api/livekit/settings", headers=h, json={
        "greeting_enabled": True, "greeting_text": "Ready when you are.", "prewarm": True,
    }).json()
    assert st1["greeting_enabled"] is True and st1["greeting_text"] == "Ready when you are."
    assert st1["greeting_cached"] is True
    assert len(calls) == 1
    hit = custom_voice.lookup_cached_pcm("Ready when you are.")
    assert hit == (b"\x02\x00" * 1200, custom_voice.SAMPLE_RATE)
    # Second prewarm is a cache hit (no extra synth)
    assert custom_voice.prewarm_phrase("Ready when you are.") is True and len(calls) == 1

    # Updating ref.wav mtime invalidates the cache cleanly
    cur_m = ref_wav.stat().st_mtime
    os.utime(ref_wav, (cur_m + 5, cur_m + 5))
    assert custom_voice.is_phrase_cached("Ready when you are.") is False

    # Toggle greeting off -> saved, chime-only mode
    st2 = client.post("/api/livekit/settings", headers=h, json={"greeting_enabled": False}).json()
    assert st2["greeting_enabled"] is False
    # Blank greeting text falls back to default
    st3 = client.post("/api/livekit/settings", headers=h, json={"greeting_text": "   "}).json()
    assert st3["greeting_text"] == live_api.DEFAULT_GREETING


def test_unified_orchestrator_bridge_and_matching(tmp_path):
    from .livekit_agent.commands import match_chats

    store = FakeStore()
    store.sessions["s2"] = {"id": "s2", "title": "Hack The Box Recon", "adapter": "claude", "mode": "edit", "theme": "security"}
    store.list_sessions = lambda limit=40: list(store.sessions.values())[:limit]
    hub = FakeHub(store, busy=0.4)
    cancelled = []
    async def fake_cancel(sid):
        cancelled.append(sid)
        return True
    hub.cancel_turn = fake_cancel

    client, *_ = make_client(tmp_path, hub=hub, store=store)
    bh = {"x-kb-bridge": "worker-secret"}

    # Rich bridge/chats manifest
    r = client.get("/api/livekit/bridge/chats", headers=bh)
    assert r.status_code == 200
    chats = r.json()["chats"]
    htb = next(c for c in chats if c["id"] == "s2")
    assert htb["title"] == "Hack The Box Recon" and htb["theme"] == "security" and htb["running"] is True

    # Bridge cancel endpoint (requires bridge token)
    assert client.post("/api/livekit/bridge/cancel", json={"session_id": "s2"}).status_code == 403
    rc = client.post("/api/livekit/bridge/cancel", headers=bh, json={"session_id": "s2"})
    assert rc.status_code == 200 and rc.json()["cancelled"] is True and cancelled == ["s2"]

    # Queue mode (interrupt=False) waits instead of forcing an interrupt
    rq = client.post("/api/livekit/bridge/turn", headers=bh, json={"session_id": "s1", "text": "after this", "interrupt": False})
    evs = [json.loads(x) for x in rq.text.splitlines() if x.strip()]
    assert evs[0]["type"] == "queued" and hub.forced == []

    # match_chats: single match, ambiguous tie, and no match
    sample = [
        {"id": "1", "title": "Hack The Box Recon", "theme": "security", "last_user": "run nmap"},
        {"id": "2", "title": "Hack The Box Web", "theme": "security", "last_user": "check sqli"},
        {"id": "3", "title": "K9 Canvases Shop", "theme": "engineering", "last_user": "fix stripe"},
    ]
    assert [c["id"] for c in match_chats("shop", sample)] == ["3"]
    assert [c["id"] for c in match_chats("hack the box", sample)] == ["1", "2"]
    assert match_chats("nonexistent project", sample) == []


def test_pronounce_for_tts_developer_text():
    from .voice import pronounce_for_tts

    assert pronounce_for_tts("Checked `zlive.json` and `agent.py`.") == \
        "Checked zlive dot jason and agent dot pie."
    assert pronounce_for_tts("Edit core/harness/custom_voice.py now.") == \
        "Edit core slash harness slash custom voice dot pie now."
    assert pronounce_for_tts("Fixed UI/UX in showOnScreen for CVE-2025-1234.") == \
        "Fixed U I and U X in show On Screen for C V E 2025 1234."
    assert pronounce_for_tts("Listening on 127.0.0.1 with v3.14.8 and SQLite.") == \
        "Listening on 127 dot 0 dot 0 dot 1 with version 3 point 14 point 8 and sequel-lite."
    assert pronounce_for_tts("Toggle on/off and/or yes/no in .venv.") == \
        "Toggle on/off and/or yes/no in dot V env."
    assert pronounce_for_tts("Switched f5-tts-mlx to mlx-audio for OSINT and JSON.") == \
        "Switched F 5 T T S M L X to M L X audio for OH-sint and jason."
    assert pronounce_for_tts("Check README.md now.") == "Check README dot M D now."


def test_sentence_tokenizer_keeps_file_names_whole():
    pytest.importorskip("livekit.agents")  # the optional voice packages
    from .voice import pronounce_for_tts

    # LiveKit's StreamAdapter tokenizer must NOT split filenames like README.md / zlive.json on '.'
    from .livekit_agent.local_plugins import CodeSafeSentenceTokenizer
    tok = CodeSafeSentenceTokenizer()
    sents = tok.tokenize("Check README.md and zlive.json now. Then open custom_voice.py.")
    assert sents == ["Check README.md and zlive.json now.", "Then open custom_voice.py."]
    assert [pronounce_for_tts(s) for s in sents] == [
        "Check README dot M D and zlive dot jason now.",
        "Then open custom voice dot pie.",
    ]


@pytest.mark.parametrize("apple, engines", [
    (True, ["chatterbox", "qwen3", "f5"]),
    (False, ["chatterbox_torch", "pocket", "f5_torch"]),
])
def test_custom_voice_engine_selection_and_cache_isolation(tmp_path, monkeypatch, apple, engines):
    from .livekit_agent import custom_voice

    first, missing, other = engines
    monkeypatch.setattr(custom_voice, "is_apple_silicon", lambda: apple)
    monkeypatch.setenv("KB_CUSTOM_VOICE_DIR", str(tmp_path / "cv"))
    vdir = tmp_path / "cv" / "voices" / "testvoice"
    vdir.mkdir(parents=True)
    ref_wav = vdir / "ref.wav"
    ref_wav.write_bytes(b"RIFF" + b"\x00" * 40)
    (vdir / "ref.txt").write_text("hello world", encoding="utf-8")
    (vdir / "meta.json").write_text(json.dumps({"id": "testvoice", "name": "Test", "duration_s": 5.0}), encoding="utf-8")
    monkeypatch.setattr(custom_voice, "engine_installed", lambda eid: eid in {first, other})

    client, *_ = make_client(tmp_path)
    h = {"x-test-auth": "1"}

    st = client.get("/api/livekit/custom-voice", headers=h).json()
    assert st["engine"] == first
    assert sorted(e["id"] for e in st["engines"]) == sorted(engines)

    # Cache a phrase under the first engine; switching to the other must treat it as uncached
    info = custom_voice._cache_entry_path("Checked zlive.json.", engine=first)
    assert info is not None
    custom_voice._write_cache_pcm(info[0], info[1], info[2], custom_voice.DEFAULT_STEPS, 1.0, b"\x01\x02" * 100, engine=first)
    assert custom_voice.is_phrase_cached("Checked zlive.json.", engine=first) is True
    assert custom_voice.is_phrase_cached("Checked zlive.json.", engine=other) is False

    # Switch engine via API
    r = client.post("/api/livekit/custom-voice/engine", headers=h, json={"engine": other})
    assert r.status_code == 200 and r.json()["engine"] == other
    assert custom_voice.active_engine() == other
    assert custom_voice.is_phrase_cached("Checked zlive.json.") is False

    # Switch back -> cached again
    r2 = client.post("/api/livekit/custom-voice/engine", headers=h, json={"engine": first})
    assert r2.status_code == 200 and r2.json()["engine"] == first
    assert custom_voice.is_phrase_cached("Checked zlive.json.") is True

    # Unknown or uninstalled engine rejected with 400
    assert client.post("/api/livekit/custom-voice/engine", headers=h, json={"engine": "bogus"}).status_code == 400
    assert client.post("/api/livekit/custom-voice/engine", headers=h, json={"engine": missing}).status_code == 400


def test_wake_templates_sync_round_trip(tmp_path):
    client, *_ = make_client(tmp_path)
    h = {"x-test-auth": "1"}

    # Empty initially
    r0 = client.get("/api/livekit/wake-templates", headers=h)
    assert r0.status_code == 200
    assert r0.json() == {"templates": {}, "threshold": None}

    # Save trained wake-word embeddings + threshold
    payload = {
        "templates": {
            "Hey KB Assistant": {
                "label": "Hey KB Assistant",
                "at": 1797900000000,
                "spread": 0.042,
                "samples": [[[0.1, 0.2], [0.3, 0.4]]],
            }
        },
        "threshold": 0.085,
    }
    r1 = client.post("/api/livekit/wake-templates", headers=h, json=payload)
    assert r1.status_code == 200 and r1.json() == {"ok": True, "count": 1}

    # Private 0600 file on disk
    p = tmp_path / "wake_templates.json"
    assert p.exists() and (p.stat().st_mode & 0o777) == 0o600

    # Another device fetches it back
    r2 = client.get("/api/livekit/wake-templates", headers=h)
    assert r2.status_code == 200
    body = r2.json()
    assert body["threshold"] == 0.085
    assert "hey kb assistant" in body["templates"]
    assert body["templates"]["hey kb assistant"]["label"] == "Hey KB Assistant"


def test_hermes_text_chat_endpoint_routes_and_returns_history(tmp_path, monkeypatch):
    pytest.importorskip("livekit.agents")  # the optional voice packages
    from .livekit_agent import config as lk_config, text_chat

    monkeypatch.setattr(
        lk_config,
        "_build",
        lambda *_a, **_k: (lk_config.Config(google_api_key="test-key"), tmp_path / "livekit.json", []),
    )
    seen = {}

    async def fake_turn(cfg, text, *, general=False, image_b64="", live_note="", bridge=None):
        seen["text"] = text
        seen["general"] = general
        seen["has_bridge"] = bool(bridge and "send_to_chat" in bridge)
        return {
            "id": "txt-1",
            "reply": "42",
            "model": "gemini-3.5-flash-lite",
            "route": "general",
            "cards": [],
            "exchanges": [{"id": "txt-1", "t": 1, "route": "general", "you": text, "hermes": "42"}],
            "gemini_today": {"total": 1, "ready_count": 4, "pool": []},
        }

    monkeypatch.setattr(text_chat, "handle_text_turn", fake_turn)
    client, *_ = make_client(tmp_path)
    r = client.post(
        "/api/livekit/text",
        headers={"x-test-auth": "1"},
        json={"text": "what is 6 * 7?", "general": True},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["reply"] == "42" and body["model"] == "gemini-3.5-flash-lite"
    assert seen == {"text": "what is 6 * 7?", "general": True, "has_bridge": True}
