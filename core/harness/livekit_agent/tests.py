"""Tests for the optional LiveKit worker: no network, no keys."""
import json

import pytest

from .commands import match_chat, parse_command
from .config import Config, ConfigError, config_status, ensure_local_keys, load_config
from .general_route import explicit_route, parse_label
from .routing import route_model
from .url_safety import is_safe_ip, is_safe_url

ENV_NAMES = (
    "LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET",
    "ELEVEN_API_KEY", "GOOGLE_API_KEY",
)


def test_route_model():
    cfg = Config(main_model="main-model", cheap_model="cheap-model")
    assert route_model("what time is it", cfg) == "cheap-model"
    assert route_model("Can you see the camera and describe it", cfg) == "main-model"
    assert route_model("search for that story", cfg) == "main-model"
    assert route_model("open the file for me", cfg) == "cheap-model"
    assert route_model(" ".join(["word"] * 40), cfg) == "main-model"


def test_transient_failures_escalate_cooldown_and_reset_on_success(tmp_path, monkeypatch):
    from . import usage

    monkeypatch.setenv("KB_GEMINI_USAGE", str(tmp_path / "gemini_usage.json"))

    def expire():
        path = tmp_path / "gemini_usage.json"
        data = json.loads(path.read_text())
        data["models"]["m"]["cooldown_until"] = time.time() - 1
        path.write_text(json.dumps(data))

    usage.record("m", False, "timeout")
    assert 88 < usage.cooldown_remaining("m") < 91
    failed = usage.snapshot()["models"]["m"]["failed"]
    usage.record("m", False, "timeout")
    assert usage.snapshot()["models"]["m"]["failed"] == failed
    assert 88 < usage.cooldown_remaining("m") < 91

    expire()
    usage.record("m", False, "503 overloaded")
    assert 298 < usage.cooldown_remaining("m") < 301
    expire()
    usage.record("m", False, "request timed out")
    assert 898 < usage.cooldown_remaining("m") < 901

    usage.record("m", True)
    assert usage.cooldown_remaining("m") == 0
    assert "transient_streak" not in usage.snapshot()["models"]["m"]
    usage.record("m", False, "timeout")
    assert 88 < usage.cooldown_remaining("m") < 91


def test_fallback_availability_records_timeout_once_and_clears_on_recovery(tmp_path, monkeypatch):
    import types
    from livekit.agents import llm
    from . import usage
    from .routed_llm import RoutedLLM

    monkeypatch.setenv("KB_GEMINI_USAGE", str(tmp_path / "gemini_usage.json"))
    cfg = Config(main_model="main-model", cheap_model="cheap-model", fallback_models="mid-model", google_api_key="x")
    routed = RoutedLLM(cfg)
    chain = routed._chain("mid-model")
    assert chain._attempt_timeout == 3.5 and chain._first_token_timeout == 3.5
    fake = types.SimpleNamespace(model="mid-model")

    chain.emit("llm_availability_changed", llm.AvailabilityChangedEvent(llm=fake, available=False))
    entry = usage.snapshot()["models"]["mid-model"]
    assert entry["failed"] == 1 and entry["last_error"] == "timeout"
    until = routed._cool_until["mid-model"]
    chain.emit("llm_availability_changed", llm.AvailabilityChangedEvent(llm=fake, available=False))
    assert usage.snapshot()["models"]["mid-model"]["failed"] == 1
    assert routed._cool_until["mid-model"] <= until + 0.1
    chain.emit("llm_availability_changed", llm.AvailabilityChangedEvent(llm=fake, available=True))
    assert "mid-model" not in routed._cool_until


def test_url_safety():
    assert is_safe_url("https://example.com/page")
    assert is_safe_url("http://8.8.8.8/")
    assert not is_safe_url("http://127.0.0.1/")
    assert not is_safe_url("http://localhost:8080")
    assert not is_safe_url("http://169.254.169.254/latest/meta-data")
    assert not is_safe_url("file:///etc/passwd")
    assert not is_safe_url("ftp://example.com")
    assert not is_safe_url("http://user:pass@example.com")
    assert is_safe_ip("8.8.8.8")
    assert not is_safe_ip("10.0.0.1")
    assert not is_safe_ip("::1")


def test_config_status_does_not_leak(tmp_path):
    path = tmp_path / "livekit.json"
    secrets = (
        "SECRET_LK_KEY", "SECRET_LK_SECRET",
        "SECRET_ELEVEN_KEY", "SECRET_GOOGLE_KEY",
    )
    path.write_text(json.dumps({
        "livekit_url": "wss://example.livekit.cloud",
        "api_key": secrets[0],
        "api_secret": secrets[1],
        "eleven_api_key": secrets[2],
        "voice_id": "custom-voice",
        "google_api_key": secrets[3],
    }), encoding="utf-8")
    path.chmod(0o600)
    status = config_status(load_config(path))
    blob = json.dumps(status)
    for secret in secrets:
        assert secret not in blob
    assert status["configured"] is True
    assert status["livekit_url_set"] is True
    assert all(v for k, v in status["secrets_present"].items() if not k.startswith("local_"))


def test_load_config_names_missing_field(tmp_path, monkeypatch):
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    path = tmp_path / "livekit.json"
    path.write_text("{}", encoding="utf-8")
    path.chmod(0o600)
    with pytest.raises(ConfigError) as exc:
        load_config(path)
    assert "livekit_url" in str(exc.value)
    assert "api_secret" in str(exc.value)


def test_load_config_rejects_loose_mode(tmp_path):
    path = tmp_path / "livekit.json"
    path.write_text("{}", encoding="utf-8")
    path.chmod(0o644)
    with pytest.raises(ConfigError) as exc:
        load_config(path)
    assert "600" in str(exc.value)


# ---- local_plugins (on-device Whisper STT, macOS say TTS) ----
import asyncio
import io
import time
import wave
from unittest import mock

from livekit import rtc

from .. import voice as harness_voice
from . import local_plugins

needs_say = pytest.mark.skipif(
    not harness_voice.available(), reason="macOS say not available"
)


async def _collect_frames(stream):
    return [ev.frame async for ev in stream]


def _wav_to_frame(wav_bytes: bytes) -> rtc.AudioFrame:
    with wave.open(io.BytesIO(wav_bytes), "rb") as wav:
        return rtc.AudioFrame(
            data=wav.readframes(wav.getnframes()),
            sample_rate=wav.getframerate(),
            num_channels=wav.getnchannels(),
            samples_per_channel=wav.getnframes(),
        )


@needs_say
def test_say_tts_real_synthesis():
    async def run():
        say = local_plugins.SayTTS()
        async with say.synthesize("Hello there.") as stream:
            return await _collect_frames(stream)

    frames = asyncio.run(run())
    assert len(frames) > 0
    assert all(f.sample_rate == 22050 and f.num_channels == 1 for f in frames)


def test_say_tts_nothing_to_speak_is_silent_and_does_not_raise():
    async def run():
        say = local_plugins.SayTTS()
        with mock.patch.object(
            local_plugins.harness_voice, "synthesize", side_effect=ValueError("empty")
        ):
            async with say.synthesize("```code```") as stream:
                return await _collect_frames(stream)

    frames = asyncio.run(run())  # 1.9.5 needs >0 audio for non-blank text: 20 ms silence
    assert sum(f.samples_per_channel for f in frames) <= 22050 // 10
    assert all(not any(bytes(f.data)) for f in frames)


def test_say_tts_update_options():
    say = local_plugins.SayTTS(voice="A", rate=100)
    say.update_options(voice="B", rate=150)
    assert (say._voice, say._rate) == ("B", 150)


def test_code_safe_tokenizer_flushes_first_clause_before_rest_arrives():
    async def run():
        stream = local_plugins.CodeSafeSentenceTokenizer(
            min_sentence_len=10, stream_context_len=3, first_clause=True
        ).stream()
        for ch in "Let me check that first, t":
            stream.push_text(ch)
        first = await asyncio.wait_for(stream.__anext__(), timeout=0.5)
        for ch in "hen I will continue with the remaining work.":
            stream.push_text(ch)
        stream.end_input()
        rest = [tok.token async for tok in stream]
        return first.token, rest

    first, rest = asyncio.run(run())
    assert first == "Let me check that first,"
    assert rest == ["then I will continue with the remaining work."]


def test_list_chats_caches_success_snapshot_briefly(monkeypatch):
    from . import chat_bridge

    monkeypatch.setenv(chat_bridge.TOKEN_ENV, "token")
    chat_bridge._CHATS_CACHE.clear()
    calls = []

    class Resp:
        status_code = 200

        def json(self):
            return {"chats": [{"id": "s1", "title": "Shop"}, {"id": "", "title": "skip"}]}

    class Client:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, headers=None):
            calls.append((url, headers))
            return Resp()

    monkeypatch.setattr(chat_bridge.httpx, "AsyncClient", Client)
    first = asyncio.run(chat_bridge.list_chats("http://127.0.0.1:8787"))
    assert first == [{"id": "s1", "title": "Shop"}]
    first[0]["title"] = "Mutated"
    second = asyncio.run(chat_bridge.list_chats("http://127.0.0.1:8787"))
    assert second == [{"id": "s1", "title": "Shop"}]
    assert len(calls) == 1

    key = ("http://127.0.0.1:8787", "token")
    stamp, chats = chat_bridge._CHATS_CACHE[key]
    chat_bridge._CHATS_CACHE[key] = (stamp - chat_bridge.CHATS_CACHE_TTL_S - 1, chats)
    asyncio.run(chat_bridge.list_chats("http://127.0.0.1:8787"))
    assert len(calls) == 2


@needs_say
def test_whisper_stt_transcribes_say_speech():
    wav_bytes = harness_voice.synthesize("Switch to the next chat please")
    frame = _wav_to_frame(wav_bytes)
    whisper = local_plugins.WhisperSTT()
    whisper.preload()
    start = time.perf_counter()
    event = asyncio.run(whisper.recognize([frame]))
    print(f"whisper recognize: {time.perf_counter() - start:.2f}s, "
          f"clip {frame.samples_per_channel / frame.sample_rate:.1f}s")
    assert event.type == stt_final()
    assert "next chat" in event.alternatives[0].text.lower()


def stt_final():
    from livekit.agents import stt
    return stt.SpeechEventType.FINAL_TRANSCRIPT


def test_whisper_stt_silence_and_empty_return_empty_text():
    whisper = local_plugins.WhisperSTT()
    silent = rtc.AudioFrame(
        data=bytes(16000 * 2), sample_rate=16000, num_channels=1, samples_per_channel=16000
    )
    assert asyncio.run(whisper.recognize([silent])).alternatives[0].text == ""
    assert asyncio.run(whisper.recognize([])).alternatives[0].text == ""


def test_chat_commands():
    assert parse_command("Hermes, next chat.") == {"action": "next"}
    assert parse_command("go back to the previous chat please") == {"action": "prev"}
    assert parse_command("start a new chat in plan mode") == {"action": "new", "mode": "plan"}
    assert parse_command("new chat") == {"action": "new"}
    assert parse_command("which chat am I in?") == {"action": "which"}
    assert parse_command("switch to the shop chat") == {"action": "open", "query": "shop", "explicit": True}
    assert parse_command("switch to the next step in the build") == {
        "action": "open", "query": "next step in the build", "explicit": False}
    assert parse_command("switch to plan mode") is None
    assert parse_command("switch to it") is None
    assert parse_command("turn on general questions") == {"action": "general_on"}
    assert parse_command("what's the weather tomorrow") is None
    assert parse_command("next chat " + "word " * 12) is None


def test_match_chat():
    chats = [{"id": "1", "title": "K9 Canvases shop build"}, {"id": "2", "title": "Cherri Music merch"}]
    assert match_chat("k9 shop", chats)["id"] == "1"
    assert match_chat("cherri", chats)["id"] == "2"
    assert match_chat("next step in the build", chats) is None
    assert match_chat("", chats) is None


def test_general_routing_phrases():
    assert explicit_route("Quick question, how tall is Everest?") == ("general", "how tall is Everest?")
    assert explicit_route("Hermes, ask Gemini what a kamea is") == ("general", "what a kamea is")
    assert explicit_route("tell the chat to run the tests") == ("chat", "run the tests")
    assert explicit_route("quick question") is None
    assert explicit_route("what's new") is None
    assert parse_label("GENERAL") == "general"
    assert parse_label(" general.\n") == "general"
    assert parse_label("CHAT") == "chat" and parse_label("") == "chat" and parse_label("maybe") == "chat"


def test_engines_need_different_keys(tmp_path):
    cfg = Config()
    assert cfg.missing("local") == ["local_api_key", "local_api_secret"]
    assert "eleven_api_key" in cfg.missing("cloud")
    path = tmp_path / "livekit.json"
    path.write_text(json.dumps({"voice_id": "v"}), encoding="utf-8")
    path.chmod(0o600)
    ensure_local_keys(path)
    data = json.loads(path.read_text())
    assert data["voice_id"] == "v" and data["local_api_key"].startswith("kblocal") and len(data["local_api_secret"]) > 30
    assert path.stat().st_mode & 0o777 == 0o600
    first = data["local_api_secret"]
    ensure_local_keys(path)
    assert json.loads(path.read_text())["local_api_secret"] == first
    loaded = load_config(path, engine="local")
    assert loaded.server("local")[0] == "ws://127.0.0.1:7880"


def test_general_on_sends_everything_to_gemini_and_routing_needs_no_handoff():
    """The maintainer directs it (2026-12-18): General on = Gemini for every non-command turn.
    The route is decided from the text and the switch alone, so llm_node gets the same answer
    even when LiveKit skipped on_user_turn_completed (that once sent a weather question to a chat)."""
    import asyncio
    from .agent import HermesAgent

    a = HermesAgent.__new__(HermesAgent)
    a._decided, a._meta = None, {"bridge_url": ""}
    for on, text, kind in [
        (True, "What's the weather in Boston today?", "general"),
        (True, "Fix the failing test in the repo", "general"),
        (True, "tell the chat to run the tests", "chat"),
        (True, "next chat", "command"),
        (False, "What's the weather in Boston today?", "chat"),
    ]:
        a._general_on = (lambda v: (lambda: v))(on)
        a._decided = None
        assert asyncio.run(a._decide(text))["kind"] == kind, (on, text)


def test_general_answers_fall_back_to_the_other_model_and_never_go_silent(monkeypatch, tmp_path):
    monkeypatch.setenv("KB_VOICE_HISTORY", str(tmp_path / "voice_history.json"))
    import asyncio
    from .agent import HermesAgent, _gemini_failure_text
    from .routed_llm import RoutedLLM

    cfg = Config(main_model="main-model", cheap_model="cheap-model", fallback_models="mid-model,lite-2", google_api_key="x")
    r = RoutedLLM(cfg)
    chain = r._chain("main-model")
    assert [m.model for m in chain._llm_instances] == ["main-model", "mid-model", "cheap-model", "lite-2"]
    assert [m.model for m in r._chain("cheap-model")._llm_instances] == ["cheap-model", "main-model", "mid-model", "lite-2"]
    assert "out of requests" in _gemini_failure_text(Exception("429 RESOURCE_EXHAUSTED quota"))
    assert "didn't answer" in _gemini_failure_text(Exception("503 UNAVAILABLE"))

    # A Gemini failure in General mode is spoken, not swallowed.
    from livekit.agents import Agent, llm
    a = HermesAgent.__new__(HermesAgent)
    a._decided, a._meta = None, {"bridge_url": ""}
    a._prior, a._rec = [], None
    a._general_on = lambda: True

    async def failing(*args, **kwargs):
        raise RuntimeError("failed to generate LLM completion (429 quota)")
        yield ""
    orig = Agent.default.llm_node
    Agent.default.llm_node = failing
    try:
        ctx = llm.ChatContext()
        ctx.add_message(role="user", content="what's the weather")
        out = asyncio.run(_collect(a._answer(ctx, [], None)))
    finally:
        Agent.default.llm_node = orig
    assert out == ["All free-tier Gemini models are out of requests for today. Turn General off to route straight to your chat's model instead."]


def test_voice_filler_is_spoken_after_dead_air_and_not_saved(monkeypatch):
    import asyncio
    from livekit.agents import FlushSentinel, llm
    from . import agent as ag

    monkeypatch.setattr(ag, "FILLER_AFTER_SECONDS", 0.01)
    state = {"key": "", "started": time.monotonic(), "text": False, "filler": False}
    agent = ag.HermesAgent.__new__(ag.HermesAgent)

    async def slow():
        await asyncio.sleep(0.03)
        yield "Here is the answer."

    out = asyncio.run(_collect(agent._first_text_with_filler(slow(), state)))
    assert isinstance(out[0], ag._SpokenFiller) and isinstance(out[1], FlushSentinel)
    assert out[2] == "Here is the answer." and state["text"] and state["filler"]

    late_state = {"key": "", "started": time.monotonic() - 1, "text": False, "filler": False}

    async def immediate():
        yield "Done."

    late = asyncio.run(_collect(agent._first_text_with_filler(immediate(), late_state)))
    assert isinstance(late[0], ag._SpokenFiller) and isinstance(late[1], FlushSentinel)
    assert late[2] == "Done."

    saved = []
    agent._decided, agent._prior, agent._rec = None, [], None
    agent._save = lambda *args: saved.append(args)

    async def decide(_text):
        return {"kind": "general", "general_on": False}

    async def route(_route, _ctx, _tools, _settings):
        yield ag._SpokenFiller("Checking that...")
        yield FlushSentinel()
        yield "Answer."

    agent._decide, agent._route = decide, route
    ctx = llm.ChatContext()
    ctx.add_message(role="user", content="question")
    result = asyncio.run(_collect(agent._answer(ctx, [], None)))
    assert isinstance(result[0], ag._SpokenFiller) and result[2] == "Answer."
    assert saved[-1][3] == "Answer."


def test_prewarm_caches_voice_fillers(monkeypatch):
    import sys
    import threading
    from . import agent as ag
    from . import custom_voice as cv

    calls = []
    monkeypatch.setattr(ag, "SERVER", "cloud")
    monkeypatch.setattr(cv, "is_available", lambda: True)
    monkeypatch.setattr(cv, "is_configured", lambda: True)
    monkeypatch.setattr(cv, "active_engine", lambda: "chatterbox")
    monkeypatch.setattr(cv, "preload", lambda: calls.append("preload"))
    monkeypatch.setattr(cv, "prewarm_phrase", lambda phrase: calls.append(phrase))

    class ImmediateThread:
        def __init__(self, *, target, name=None, daemon=None):
            self._target = target

        def start(self):
            self._target()

    monkeypatch.setattr(threading, "Thread", ImmediateThread)
    monkeypatch.setitem(sys.modules, "core.harness.livekit_agent.custom_voice", cv)
    ag._prewarm(None)
    assert calls == ["preload", *ag.ACKS, *ag.FILLERS]


def test_voice_history_is_kept_across_calls_and_handed_to_gemini(monkeypatch, tmp_path):
    """Each call is a fresh session: what was said before is saved, given back to Gemini on the
    next call (commands left out), shown via load(), and forgotten on request."""
    import asyncio
    from livekit.agents import Agent, llm
    from . import history
    from .agent import HermesAgent

    path = tmp_path / "voice_history.json"
    monkeypatch.setenv("KB_VOICE_HISTORY", str(path))
    history.record("t1", "how tall is the eiffel tower", "About 330 metres.", "general")
    history.record("t2", "next chat", "Now in Shop.", "command")
    history.record("t1", "how tall is the eiffel tower", "About 330 metres, with antennas.", "general")
    assert [x["id"] for x in history.load()] == ["t1", "t2"]  # an exchange is updated, not repeated
    assert oct(path.stat().st_mode & 0o777) == "0o600"
    assert history.context() == [("user", "how tall is the eiffel tower"), ("assistant", "About 330 metres, with antennas.")]

    # The next call: Gemini sees the earlier exchange before this call's question.
    seen = {}

    async def fake_llm(agent, chat_ctx, tools, settings):
        seen["msgs"] = [(m.role, m.text_content) for m in chat_ctx.items if getattr(m, "role", None)]
        yield "It opened in 1889."

    a = HermesAgent.__new__(HermesAgent)
    a._decided, a._meta, a._rec = None, {"bridge_url": ""}, None
    a._prior = history.context()
    a._general_on = lambda: True
    orig = Agent.default.llm_node
    Agent.default.llm_node = fake_llm
    try:
        ctx = llm.ChatContext()
        ctx.add_message(role="system", content="instructions")
        ctx.add_message(role="user", content="when did it open")
        out = asyncio.run(_collect(a._answer(ctx, [], None)))
    finally:
        Agent.default.llm_node = orig
    assert out == ["It opened in 1889."]
    assert seen["msgs"] == [("system", "instructions"), ("user", "how tall is the eiffel tower"),
                            ("assistant", "About 330 metres, with antennas."), ("user", "when did it open")]
    saved = history.load()
    assert [(x["route"], x["you"], x["hermes"]) for x in saved][-1] == ("general", "when did it open", "It opened in 1889.")
    assert len(ctx.items) == 2  # the call's own context is left as it was

    # "Forget our conversation" empties it.
    assert parse_command("Hermes, forget our conversation") == {"action": "forget"}
    assert parse_command("clear the history") == {"action": "forget"}
    assert parse_command("forget about the meeting") is None
    history.clear()
    assert history.load() == [] and history.context() == []


async def _collect(gen):
    return [x async for x in gen]


def test_web_search_tries_backends_until_one_gives_real_links(monkeypatch):
    import asyncio
    import sys
    import types
    from . import tools

    asked = []

    class FakeDDGS:
        def __init__(self, timeout=None):
            pass

        def text(self, query, max_results=5, backend="auto"):
            asked.append(backend)
            if backend == "duckduckgo":  # a backend's own relative redirect links only
                return [{"title": "x", "href": "/go/v1/abc", "body": "x"}] * 5
            if backend == "brave":
                raise RuntimeError("No results found.")
            return [{"title": f"Result {i}", "href": f"https://example.com/{i}", "body": "snippet"} for i in range(5)]

    monkeypatch.setitem(sys.modules, "ddgs", types.SimpleNamespace(DDGS=FakeDDGS))
    out = asyncio.run(tools.web_search.__wrapped__("weather in Chicago"))
    assert asked == ["duckduckgo", "brave", "startpage"]
    assert out.startswith("1. Result 0 - snippet (https://example.com/0)")
    assert "/go/v1" not in out


def test_small_tools_on_this_mac():
    import asyncio
    from .tools import calculate_expression, convert, now

    assert calculate_expression("15% of 84") == "15% of 84 = 12.6"
    assert calculate_expression("2^10") == "2^10 = 1024"
    assert calculate_expression("(3+4)*2.5") == "(3+4)*2.5 = 17.5"
    assert calculate_expression("1/0") == "That divides by zero."
    for bad in ("__import__('os')", "open('x')", "10**10**10", "().__class__"):
        assert calculate_expression(bad).startswith("Couldn't calculate"), bad
    assert convert(70, "F", "C") == "70 F = 21.1111 C"
    assert convert(5, "miles", "km") == "5 miles = 8.04672 km"
    assert convert(10, "pounds", "kg") == "10 pounds = 4.53592 kg"
    assert convert(1, "m", "lb").startswith("Can't convert")
    assert asyncio.run(now.__wrapped__("Mars/Base")).startswith("Unknown time zone")
    assert "JST" in asyncio.run(now.__wrapped__("Asia/Tokyo"))


def test_read_page_returns_links_and_text(monkeypatch):
    import asyncio
    from . import tools

    body = b"""<html><head><title>Example Co</title></head><body>
    <h1>Example Co</h1><p>Open source security tools.</p>
    <a href="/about">About</a><a href="https://example.com/blog">Blog</a>
    <a href="mailto:x@example.com">mail</a>
    <script>var x=1</script>
    </body></html>"""

    class FakeResp:
        status_code = 200
        headers = {"content-type": "text/html"}
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def aiter_bytes(self):
            yield body

    class FakeClient:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        def stream(self, *a, **k): return FakeResp()

    def _pub(url): return True
    monkeypatch.setattr(tools.httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(tools, "_public_host", _pub)

    out = asyncio.run(tools.read_page.__wrapped__("https://example.com"))
    assert "URL: https://example.com" in out
    assert "Title: Example Co" in out
    assert "Open source security tools." in out
    assert "Links:" in out
    assert "About: https://example.com/about" in out
    assert "Blog: https://example.com/blog" in out
    assert "mailto" not in out
    assert "var x=1" not in out


def test_currency_and_weather_are_keyless_stock_tools(monkeypatch):
    import asyncio
    import httpx
    from . import tools

    calls: list[tuple[str, dict | None]] = []

    async def fake_fetch(url, params=None):
        calls.append((url, params))
        if url.endswith("/rate/USD/EUR"):
            return {"date": "2026-12-20", "base": "USD", "quote": "EUR", "rate": 0.93}
        if "geocoding-api" in url:
            if (params or {}).get("name") == "Nowhere":
                return {"results": []}
            return {"results": [{"name": "Chicago", "admin1": "Illinois",
                                 "country": "United States", "latitude": 41.85, "longitude": -87.65}]}
        if "api.open-meteo.com" in url:
            return {"current": {"temperature_2m": 2.2, "apparent_temperature": -3.1,
                                "weather_code": 0, "wind_speed_10m": 20.4, "relative_humidity_2m": 76}}
        raise AssertionError(url)

    monkeypatch.setattr(tools, "_fetch_json", fake_fetch)
    tools._currency_cache.clear()
    usd_eur = "10 USD = 9.3 EUR (reference rate 2026-12-20) — rates: Frankfurter."
    assert asyncio.run(tools.convert_currency.__wrapped__(10, "$", "eur")) == usd_eur
    assert asyncio.run(tools.convert_currency.__wrapped__(10, "usd", "eur")) == usd_eur  # cached
    assert [u for u, _ in calls if "frankfurter" in u] == ["https://api.frankfurter.dev/v2/rate/USD/EUR"]
    assert asyncio.run(tools.convert_currency.__wrapped__(10, "usd", "usd")) == "10 USD = 10 USD"
    assert asyncio.run(tools.convert_currency.__wrapped__(10, "US", "eur")).startswith("Give a three-letter")
    assert asyncio.run(tools.convert_currency.__wrapped__(-1, "usd", "eur")).startswith("Give a positive")
    tools._currency_cache.clear()

    got = asyncio.run(tools.weather.__wrapped__("Chicago"))
    assert got == ("Chicago, Illinois, United States: 2.2°C (36°F), clear sky; feels like -3.1°C (26°F); "
                   "wind 20.4 km/h (13 mph); humidity 76%. Weather data by Open-Meteo.com.")
    assert any("geocoding-api" in u for u, _ in calls) and any("api.open-meteo.com" in u for u, _ in calls)
    assert "thunderstorm" in tools.weather_text("Sea", {"temperature_2m": 12, "weather_code": 95})
    assert "current conditions unavailable" in tools.weather_text("Sea", {})
    assert asyncio.run(tools.weather.__wrapped__("Nowhere")) == "Couldn't find a city called Nowhere."

    async def offline(url, params=None):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(tools, "_fetch_json", offline)
    assert "Couldn't" in asyncio.run(tools.convert_currency.__wrapped__(10, "usd", "eur"))
    assert "Couldn't" in asyncio.run(tools.weather.__wrapped__("Chicago"))


def test_gemini_usage_is_counted_per_day_and_a_used_up_model_is_skipped(tmp_path, monkeypatch):
    from . import usage
    from .routed_llm import RoutedLLM

    monkeypatch.setenv("KB_GEMINI_USAGE", str(tmp_path / "gemini_usage.json"))
    usage.record("main-model", True)
    usage.record("main-model", True)
    usage.record("cheap-model", False, "503 UNAVAILABLE high demand")
    assert not usage.used_up("cheap-model")
    usage.record("main-model", False, "429 RESOURCE_EXHAUSTED Quota exceeded: Generate content requests "
                 "per day limit exceeded on Free Tier. limit: 20, model: main-model, 'retryDelay': '3600s'")
    snap = usage.snapshot(pool=["main-model", "mid-model", "cheap-model"])
    assert snap["total"] == 2 and snap["day"] == usage.today()
    mm = snap["models"]["main-model"]
    assert mm["requests"] == 2 and mm["failed"] == 1 and mm["used_up"] is True and mm["limit"] == 20 and mm.get("reset_at")
    assert snap["ready_count"] == 1  # mid-model ready; main-model used_up; cheap-model cooling from 503
    by_name = {row["model"]: row for row in snap["pool"]}
    assert by_name["main-model"]["state"] == "used_up"
    assert by_name["mid-model"]["state"] == "ready"
    assert by_name["cheap-model"]["state"] == "cooling" and by_name["cheap-model"]["last_error"] == "overloaded"
    assert usage.used_up("main-model")
    # A per-minute 429 is not a used-up day, but sets a short rate_limit cooldown.
    usage.record("cheap-model", False, "429 RESOURCE_EXHAUSTED requests per minute")
    assert not usage.used_up("cheap-model")
    assert usage.cooldown_remaining("cheap-model") > 0
    # Yesterday's file counts for nothing today.
    (tmp_path / "gemini_usage.json").write_text('{"day": "2000-01-01", "models": {"main-model": {"used_up": true}}}')
    assert not usage.used_up("main-model") and usage.snapshot()["total"] == 0

    # The router excludes a used-up model from the active chain and falls through remaining free-tier models.
    usage.record("main-model", False, "429 per day limit: 20")
    usage.record("mid-model", False, "503 UNAVAILABLE high demand")
    cfg = Config(main_model="main-model", cheap_model="cheap-model", fallback_models="mid-model,lite-2", google_api_key="x")
    r = RoutedLLM(cfg)
    chosen = []
    r._chain = lambda name, ordered=None: chosen.append(ordered) or type("C", (), {"chat": lambda self, **k: None})()
    from livekit.agents import llm
    ctx = llm.ChatContext()
    ctx.add_message(role="user", content="search the latest news")
    r.chat(chat_ctx=ctx)
    # main-model (used_up) is excluded; healthy cheap-model & lite-2 come before cooling mid-model
    assert chosen == [["cheap-model", "lite-2", "mid-model"]]

    # Repeated 429 hits on an already used-up model must not inflate `failed` counts;
    # and an aliased quota bucket (model: main-model) marks both models used up.
    before_fail = usage.snapshot()["models"]["main-model"]["failed"]
    usage.record("main-model", False, "429 per day limit: 20")
    assert usage.snapshot()["models"]["main-model"]["failed"] == before_fail
    usage.record("alias-model", False, '429 PerDay "quotaValue": "20", "model": "main-model"')
    assert usage.used_up("alias-model") and usage.snapshot()["models"]["alias-model"].get("quota_bucket") == "main-model"

    # Mid-tool-loop stickiness: once lite-2 succeeded and chat_ctx has a function_call,
    # RoutedLLM keeps lite-2 first so Gemini 3.x thinking models don't reject with 400 thought_signature.
    r._last_ok_model = "lite-2"
    ctx_tool = type("Ctx", (), {"items": [
        type("U", (), {"role": "user", "text_content": "search the latest news", "type": "message"})(),
        type("FC", (), {"role": "assistant", "type": "function_call"})(),
    ]})()
    chosen.clear()
    r.chat(chat_ctx=ctx_tool)
    assert chosen[0][0] == "lite-2"


def test_unified_mode_falls_back_to_chat_turn_when_all_gemini_models_fail(monkeypatch):
    import asyncio
    from livekit.agents import Agent
    from .agent import HermesAgent

    cfg = Config(livekit_url="wss://x", api_key="k", api_secret="s", eleven_api_key="e", voice_id="v", google_api_key="g")
    ag = HermesAgent(cfg, {"bridge_url": "http://127.0.0.1:9999", "session_id": "s1"}, "cloud")

    async def fail_llm(self, chat_ctx, tools, model_settings):
        raise RuntimeError("429 RESOURCE_EXHAUSTED all models used up")
        yield  # pragma: no cover

    async def fake_chat_turn(chat_ctx):
        yield "handled by open chat model"

    async def fake_list_chats(_url):
        return [{"id": "s1", "title": "Main", "adapter": "opencode", "running": False}]

    monkeypatch.setattr(Agent.default, "llm_node", fail_llm)
    monkeypatch.setattr(ag, "_chat_turn", fake_chat_turn)
    monkeypatch.setattr("core.harness.livekit_agent.agent.list_chats", fake_list_chats)

    async def run():
        out = []
        async for chunk in ag._route({"kind": "unified", "general_on": False}, object(), [], None):
            out.append(chunk)
        return out

    assert asyncio.run(run()) == ["handled by open chat model"]


def test_cloud_session_wraps_elevenlabs_with_say_fallback(monkeypatch):
    import asyncio
    from livekit.agents import tts
    from .agent import _session
    from .local_plugins import SayTTS, SwitchableTTS

    monkeypatch.setenv("LIVEKIT_API_KEY", "k")
    monkeypatch.setenv("LIVEKIT_API_SECRET", "s")
    cfg = Config(
        livekit_url="wss://x.livekit.cloud",
        api_key="k",
        api_secret="s",
        eleven_api_key="el",
        voice_id="v",
    )

    async def _build():
        return _session(cfg, "cloud", {"kb.say_voice": "Samantha", "kb.say_rate": "190"})

    sess = asyncio.run(_build())
    assert isinstance(sess.tts, SwitchableTTS)
    assert isinstance(sess.tts._backends.get("elevenlabs"), tts.FallbackAdapter)
    assert isinstance(getattr(sess, "_say_tts", None), SayTTS)


def test_web_search_site_filter_and_valid_backends(monkeypatch):
    import asyncio
    from . import tools

    for bad in ("google", "bing", "yandex"):
        assert bad not in tools.SEARCH_BACKENDS

    seen = []

    def fake_search(q, *, topic="web", max_results=5):
        seen.append((q, topic, max_results))
        return [{"title": "Example", "href": "https://example.com", "body": "Snippet"}]

    monkeypatch.setattr(tools, "_search", fake_search)
    out = asyncio.run(tools.web_search.__wrapped__("hermes", site="github.com", topic="news", max_results=8))
    assert seen == [("site:github.com hermes", "news", 8)]
    assert "Example" in out


def test_read_page_query_offset_and_js_hint(monkeypatch):
    import asyncio
    from . import tools

    body = b"""<html><head><title>SPA</title><meta name="description" content="Short meta"></head>
    <body><div id="root"></div><noscript>Enable JavaScript</noscript></body></html>"""

    class FakeResp:
        status_code = 200
        headers = {"content-type": "text/html"}
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def aiter_bytes(self):
            yield body

    class FakeClient:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        def stream(self, *a, **k): return FakeResp()

    monkeypatch.setattr(tools.httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(tools, "_public_host", lambda u: True)
    out = asyncio.run(tools.read_page.__wrapped__("https://spa.example.com"))
    assert "Short meta" in out
    assert "browse_page" in out

    # Query filtering on _page_result
    filtered = tools._page_result("https://example.com", "T", "Alpha line\nBeta secret\nGamma line", [], query="beta")
    assert "Beta secret" in filtered and "Alpha line" not in filtered


def test_browse_page_ssrf_and_gate_detection():
    import asyncio
    from . import browser_tool, tools

    assert "Refused" in asyncio.run(tools.browse_page.__wrapped__("http://127.0.0.1:8787"))
    assert "Refused" in asyncio.run(tools.browse_page.__wrapped__("file:///etc/passwd"))
    assert "Refused" in asyncio.run(tools.browse_page.__wrapped__("http://169.254.169.254/latest/meta-data/"))
    assert browser_tool._detect_gate("https://www.linkedin.com/authwall", "Sign In", "Sign in to view")
    assert not browser_tool._detect_gate("https://example.com", "Example", "Normal public article " * 100)


def test_osint_tools_ssrf_and_formatting(monkeypatch):
    import asyncio
    import httpx
    from . import osint_tools

    # SSRF / validation refusals
    assert "Refused" in asyncio.run(osint_tools.osint_ip.__wrapped__("127.0.0.1"))
    assert "Refused" in asyncio.run(osint_tools.osint_ip.__wrapped__("10.0.0.5"))
    assert "Invalid" in asyncio.run(osint_tools.osint_ip.__wrapped__("not-an-ip"))
    assert "valid public domain" in asyncio.run(osint_tools.osint_domain.__wrapped__("localhost"))

    # Mocked osint_ip
    monkeypatch.setattr(osint_tools, "_ptr_lookup", lambda ip: "dns.google")

    async def fake_rdap_ip(client, ip): return "name=LVLT-GOGL; country=US"
    async def fake_idb(client, ip): return "ports=53,443; hostnames=dns.google"
    monkeypatch.setattr(osint_tools, "_fetch_rdap_ip", fake_rdap_ip)
    monkeypatch.setattr(osint_tools, "_fetch_internetdb", fake_idb)
    ip_out = asyncio.run(osint_tools.osint_ip.__wrapped__("8.8.8.8"))
    assert "PTR: dns.google" in ip_out and "ports=53,443" in ip_out

    # Mocked osint_domain
    monkeypatch.setattr(osint_tools, "_public_host", lambda u: True)
    monkeypatch.setattr(osint_tools, "_dig_records", lambda d: {"A": ["93.184.216.34"]})
    monkeypatch.setattr(osint_tools, "_tls_info", lambda d: "issuer=DigiCert, SANs=2")
    async def fake_rdap_d(client, d): return "registrar=IANA; created=1995-08-14"
    async def fake_hdrs(client, d): return "HTTP 200 | server=ECS"
    async def fake_crt(client, d): return 2, ["example.com", "www.example.com"]
    monkeypatch.setattr(osint_tools, "_fetch_rdap_domain", fake_rdap_d)
    monkeypatch.setattr(osint_tools, "_fetch_http_headers", fake_hdrs)
    monkeypatch.setattr(osint_tools, "_fetch_crtsh", fake_crt)
    dom_out = asyncio.run(osint_tools.osint_domain.__wrapped__("example.com"))
    assert "DNS A: 93.184.216.34" in dom_out and "registrar=IANA" in dom_out and "www.example.com" in dom_out

    # Mocked osint_cve
    async def fake_kev(client):
        return {"CVE-2024-3094": {"cveID": "CVE-2024-3094", "vendorProject": "Tukaani", "product": "XZ",
                                  "vulnerabilityName": "Backdoor", "dateAdded": "2024-03-29",
                                  "dueDate": "2024-04-19", "knownRansomwareCampaignUse": "Unknown"}}
    class FakeCveResp(httpx.Response):
        def __init__(self):
            super().__init__(200, json={
                "containers": {"cna": {
                    "title": "XZ Utils Backdoor",
                    "descriptions": [{"lang": "en", "value": "Malicious code in liblzma."}],
                    "metrics": [{"cvssV3_1": {"baseScore": 10.0, "baseSeverity": "CRITICAL"}}],
                    "affected": [{"vendor": "Tukaani", "product": "XZ Utils"}],
                }}
            })
    async def fake_get(self, url, *a, **k): return FakeCveResp()
    monkeypatch.setattr(osint_tools, "_load_kev", fake_kev)
    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)
    cve_out = asyncio.run(osint_tools.osint_cve.__wrapped__("CVE-2024-3094"))
    assert "CVSS: 10.0 (CRITICAL)" in cve_out and "ACTIVELY EXPLOITED" in cve_out

    # Mocked osint_entity
    monkeypatch.setattr(osint_tools, "_search", lambda q, max_results=5: [{"title": "Jane Doe", "href": "https://example.com/jane", "body": "Security researcher"}])
    async def fake_gh(client, name): return ["janedoe (User, https://github.com/janedoe)"]
    monkeypatch.setattr(osint_tools, "_github_users", fake_gh)
    ent_out = asyncio.run(osint_tools.osint_entity.__wrapped__("Jane Doe", "security"))
    assert "janedoe" in ent_out and "Indexed LinkedIn leads" in ent_out


def test_show_on_screen_sanitizes_links_and_sends_rpc():
    import asyncio
    from .agent import HermesAgent

    sent = []

    class FakeAgent(HermesAgent):
        def __init__(self):
            pass

        async def _control(self, payload):
            sent.append(payload)
            return {"ok": True}

    a = FakeAgent()
    res = asyncio.run(
        a.show_on_screen.__wrapped__(
            a,
            "Example OSINT",
            "IP: 1.1.1.1",
            ["Cloudflare | https://one.one.one.one", "javascript:alert(1)", "https://example.com"],
        )
    )
    assert "Shown" in res
    assert len(sent) == 1
    assert sent[0]["action"] == "show_card"
    assert sent[0]["title"] == "Example OSINT"
    assert sent[0]["body"] == "IP: 1.1.1.1"
    assert sent[0]["links"] == [
        {"label": "Cloudflare", "url": "https://one.one.one.one"},
        {"label": "https://example.com", "url": "https://example.com"},
    ]


def test_custom_voice_install_status_delete_and_tts_modes(tmp_path, monkeypatch):
    import asyncio, io, wave
    import numpy as np
    from livekit.agents import tts
    from . import custom_voice
    from .agent import _build_tts
    from .local_plugins import SayTTS

    monkeypatch.setenv("KB_CUSTOM_VOICE_DIR", str(tmp_path / "cv"))
    assert not custom_voice.is_configured()

    # Build a synthetic 2-second 16 kHz mono WAV in memory
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        t = np.linspace(0, 2.0, 32000, endpoint=False)
        pcm = (np.sin(2 * np.pi * 220 * t) * 8000).astype(np.int16).tobytes()
        w.writeframes(pcm)

    st = custom_voice.install_sample(buf.getvalue(), "my_voice.wav", name="Test Voice", transcript="Hello world.")
    assert st["configured"] is True
    assert st["name"] == "Test Voice"
    assert st["duration_s"] >= 1.9
    vid = st["active_id"]
    assert vid == "test-voice"
    assert (tmp_path / "cv" / "voices" / vid / "ref.wav").is_file()
    assert (tmp_path / "cv" / "voices" / vid / "ref.txt").read_text() == "Hello world."

    # Verify _build_tts defaults to custom when configured and supports live switching
    monkeypatch.setenv("LIVEKIT_API_KEY", "k")
    monkeypatch.setenv("LIVEKIT_API_SECRET", "s")
    cfg = Config(livekit_url="wss://x.livekit.cloud", api_key="k", api_secret="s", eleven_api_key="el", voice_id="v")
    say = SayTTS()

    async def _check_modes():
        from .local_plugins import SwitchableTTS
        sys_tts = _build_tts(cfg, "local", {"kb.tts_mode": "system"}, say)
        assert isinstance(sys_tts, SwitchableTTS) and sys_tts.mode == "system"
        if custom_voice.is_available():
            auto_local = _build_tts(cfg, "local", {}, say)
            assert auto_local.mode == "custom"
            auto_cloud = _build_tts(cfg, "cloud", {}, say)
            assert auto_cloud.mode == "custom"
            # Live switching mid-call
            assert auto_cloud.set_mode("system") == "system"
            assert auto_cloud.set_mode("elevenlabs") == "elevenlabs"
            assert auto_cloud.set_mode("custom") == "custom"
        el_tts = _build_tts(cfg, "cloud", {"kb.tts_mode": "elevenlabs"}, say)
        assert el_tts.mode == "elevenlabs"
        assert isinstance(el_tts.active_tts, tts.FallbackAdapter)

    asyncio.run(_check_modes())

    st_after = custom_voice.delete_sample()
    assert st_after["configured"] is False
    assert not (tmp_path / "cv" / "voices" / vid).exists()


def test_custom_voice_splits_first_piece_and_adapts_streaming_interval(tmp_path, monkeypatch):
    import types
    from contextlib import nullcontext
    import numpy as np
    from . import custom_voice

    assert custom_voice._split_first_clause(
        "Let me check that first, then I will continue with the remaining work."
    ) == ["Let me check that first,", "then I will continue with the remaining work."]

    calls = []

    class Model:
        sample_rate = 24000

        def generate(self, **kwargs):
            calls.append((kwargs["text"], kwargs["streaming_interval"]))
            yield types.SimpleNamespace(audio=np.array([0.0, 0.25], dtype=np.float32), sample_rate=24000)

    monkeypatch.setattr(custom_voice, "_LOCK", nullcontext())
    monkeypatch.setattr(custom_voice, "_CHATTERBOX_COND_KEY", ("vid", 0))
    (tmp_path / "ref.txt").write_text("reference")
    monkeypatch.setattr(custom_voice, "_resolve_ref_files", lambda voice_id=None: ("vid", tmp_path / "ref.wav", tmp_path / "ref.txt", 0))
    monkeypatch.setattr(custom_voice, "_load_mlx_audio_model", lambda engine: Model())
    for engine in ("chatterbox", "qwen3"):
        calls.clear()
        chunks = list(custom_voice._iter_mlx_audio_chunks(
            "Let me check that first, then I will continue with the remaining work.",
            engine=engine,
            first_piece=True,
        ))
        assert calls == [
            ("Let me check that first,", 0.3),
            ("then I will continue with the remaining work.", 0.8),
        ]
        assert len(chunks) == 2 and all(chunk[1] == 24000 for chunk in chunks)


def _sine_wav(seconds: float = 2.0) -> bytes:
    import io, wave
    import numpy as np
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        t = np.linspace(0, seconds, int(16000 * seconds), endpoint=False)
        w.writeframes((np.sin(2 * np.pi * 220 * t) * 8000).astype(np.int16).tobytes())
    return buf.getvalue()


def test_custom_voice_library_add_select_rename_delete(tmp_path, monkeypatch):
    from . import custom_voice
    monkeypatch.setenv("KB_CUSTOM_VOICE_DIR", str(tmp_path / "cv"))

    a = custom_voice.install_sample(_sine_wav(), "a.wav", name="Wizard", transcript="One.")
    b = custom_voice.install_sample(_sine_wav(), "b.wav", name="Wizard", transcript="Two.")
    # Adding never overwrites: same name gets a unique id, both voices kept, newest is active.
    ids = [v["id"] for v in b["voices"]]
    assert ids == ["wizard", "wizard-2"] and b["active_id"] == "wizard-2"
    assert a["added_id"] == "wizard"

    # Adding without make_active keeps the current one.
    c = custom_voice.install_sample(_sine_wav(), "c.wav", name="Calm", transcript="Three.", make_active=False)
    assert c["active_id"] == "wizard-2" and len(c["voices"]) == 3

    assert custom_voice.select_voice("calm")["active_id"] == "calm"
    assert custom_voice.active_voice_id() == "calm"
    assert custom_voice.active_voice_id("wizard") == "wizard"  # explicit request wins
    with pytest.raises(ValueError):
        custom_voice.select_voice("nope")

    r = custom_voice.rename_voice("wizard-2", "  Hermes   Deep ")
    assert {v["id"]: v["name"] for v in r["voices"]}["wizard-2"] == "Hermes Deep"
    with pytest.raises(ValueError):
        custom_voice.rename_voice("wizard", "   ")
    with pytest.raises(ValueError):
        custom_voice.rename_voice("../etc", "x")

    # Deleting a non-active voice leaves the active one; deleting the active one falls back.
    d = custom_voice.delete_sample("wizard")
    assert d["active_id"] == "calm" and [v["id"] for v in d["voices"]] == ["calm", "wizard-2"]
    d = custom_voice.delete_sample("calm")
    assert d["active_id"] == "wizard-2" and d["configured"] is True
    # Path tricks are ignored.
    custom_voice.delete_sample("../../x")
    assert custom_voice.is_configured()


def test_custom_voice_legacy_single_voice_migrates(tmp_path, monkeypatch):
    import json
    from . import custom_voice
    d = tmp_path / "cv"
    d.mkdir()
    (d / "ref.wav").write_bytes(_sine_wav())
    (d / "ref.txt").write_text("Old voice.")
    (d / "meta.json").write_text(json.dumps({"name": "Wizard Voice", "duration_s": 2.0}))
    monkeypatch.setenv("KB_CUSTOM_VOICE_DIR", str(d))

    st = custom_voice.status()
    assert st["active_id"] == "wizard-voice" and st["name"] == "Wizard Voice"
    assert (d / "voices" / "wizard-voice" / "ref.wav").is_file()
    assert not (d / "ref.wav").exists()
    # A second upload keeps the migrated voice.
    st2 = custom_voice.install_sample(_sine_wav(), "n.wav", name="New", transcript="New.")
    assert {v["id"] for v in st2["voices"]} == {"wizard-voice", "new"}


def test_colab_voice_commands_and_reply_formatting():
    from .chat_bridge import format_colab_reply
    from .commands import parse_command

    assert parse_command("Hey Hermes, start my colab GPU please") == {"action": "colab", "op": "start", "profile": "free"}
    assert parse_command("spin up the a100 colab gpu") == {"action": "colab", "op": "start", "profile": "a100"}
    assert parse_command("stop the colab gpu") == {"action": "colab", "op": "stop"}
    assert parse_command("is my colab gpu running") == {"action": "colab", "op": "status"}
    assert parse_command("colab gpu status") == {"action": "colab", "op": "status"}
    assert parse_command("extend my colab gpu for 2 hours") == {"action": "colab", "op": "extend", "minutes": 120}
    assert parse_command("extend colab for 45 minutes") == {"action": "colab", "op": "extend", "minutes": 45}
    assert parse_command("restart my colab gpu") == {"action": "colab", "op": "restart"}
    assert parse_command("list my colab models") == {"action": "colab", "op": "profiles"}
    assert parse_command("reset my colab tunnel") == {"action": "colab", "op": "reset_tunnel"}

    # Formatting replies for auth block, running, start, stop
    assert "sign in" in format_colab_reply("status", {
        "ok": True, "installed": True, "signed_in": False, "colab_access": False,
        "auth_message": "Not signed into Google. Run colab usage to sign in.",
    }).lower()
    assert "T4" in format_colab_reply("status", {
        "ok": True, "installed": True, "signed_in": True, "colab_access": True,
        "state": "running", "hardware": "T4", "model": "deepseek-v4-pro-9b-uncensored",
        "watchdog_remaining_min": 120,
    })
    assert "stopped" in format_colab_reply("stop", {"ok": True, "running": False, "state": "stopped"}).lower()
    assert "No Colab access" in format_colab_reply("start", {"ok": False, "detail": "No Colab access"})


def test_send_to_chat_rejects_hallucinated_target_and_preserves_verbatim(monkeypatch):
    """Regression: when the user says 'this one got interrupted, keep trying' while 'ping' is open,
    even if Gemini hallucinates target_chat='integration' and rewrites the prompt, send_to_chat
    stays on the open chat ('ping') and sends the user's verbatim words."""
    import asyncio
    from . import agent as ag_mod

    sent = []

    async def fake_list_chats(burl):
        return [
            {"id": "voice-id", "title": "New integration ideas for the voice assistant", "running": False},
            {"id": "ping-id", "title": "ping", "running": False},
        ]

    async def fake_fire_turn(burl, sid, text, frame=None, *, interrupt=True, queue=False, wait_ack_s=2.0):
        sent.append((sid, text, interrupt))
        return {"type": "started", "text": ""}

    monkeypatch.setattr(ag_mod, "list_chats", fake_list_chats)
    monkeypatch.setattr(ag_mod, "fire_turn", fake_fire_turn)

    a = ag_mod.HermesAgent.__new__(ag_mod.HermesAgent)
    a._meta = {"bridge_url": "http://127.0.0.1:8787"}
    a._sid = "ping-id"
    a._title = "ping"
    a._turn_frame = None
    a._current_user_text = "Sorry, this one got interrupted again. Still step back through and keep trying."

    async def fake_control(payload):
        return {"ok": True}

    a._control = fake_control

    # Case 1: LLM hallucinates target_chat='integration' and rewrites prompt -> rejected, stays on 'ping' verbatim
    out = asyncio.run(a.send_to_chat.__wrapped__(
        a,
        message="Review the voice assistant integration plan.",
        target_chat="integration",
    ))
    assert "ping" in out
    assert sent[-1] == ("ping-id", a._current_user_text, True)

    # Case 2: User explicitly names 'voice assistant' -> allowed to route there
    a._current_user_text = "Tell my voice assistant chat to check the logs."
    out2 = asyncio.run(a.send_to_chat.__wrapped__(
        a,
        message="Check the logs.",
        target_chat="voice assistant",
    ))
    assert "New integration ideas" in out2
    assert sent[-1] == ("voice-id", "Check the logs.", False)

    # Case 3: User says "Over in our integration chat, ..." while 'ping' is open, even if LLM
    # lazily passes stale target_chat='Hack the Box attack' -> Python extracts 'integration'
    a._current_user_text = "Over in our integration chat, I want to do some UI edits."
    out3 = asyncio.run(a.send_to_chat.__wrapped__(
        a,
        message="Do some UI edits.",
        target_chat="Hack the Box attack",
    ))
    assert "New integration ideas" in out3
    assert sent[-1] == ("voice-id", "Do some UI edits.", False)
