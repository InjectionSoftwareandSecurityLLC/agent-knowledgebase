"""KB Assistant voice end-to-end check: a real call on a real LiveKit server (macOS).

    .venv/bin/python -m core.harness.live_check                  # local engine: speak, reply spoken back
    .venv/bin/python -m core.harness.live_check --engine cloud   # the same on LiveKit Cloud + ElevenLabs
    .venv/bin/python -m core.harness.live_check --camera         # also check the camera frame reaches the chat
    .venv/bin/python -m core.harness.live_check --switch         # also switch chats mid-call
    .venv/bin/python -m core.harness.live_check --command        # spoken "new chat in plan mode" moves the picker
    .venv/bin/python -m core.harness.live_check --double-tap     # tap TALK three times fast: one call only
    .venv/bin/python -m core.harness.live_check --engine cloud --general  # a general question answered by Gemini
    .venv/bin/python -m core.harness.live_check --engine cloud --general --say "What is the weather in Chicago today?"
    .venv/bin/python -m core.harness.live_check --engine cloud --general-all  # General on: even a chat request goes to Gemini
    .venv/bin/python -m core.harness.live_check --pick           # start on the other engine, swap to this one, make it default
    .venv/bin/python -m core.harness.live_check --engine cloud --fallback  # LiveKit Cloud hangs: same Cloud voice via this Mac
    .venv/bin/python -m core.harness.live_check --idle           # say nothing: the call hangs up by itself
    .venv/bin/python -m core.harness.live_check --repeat         # hang up, call again: the mic is opened (asked for) once
    .venv/bin/python -m core.harness.live_check --existing       # open one chat, pick ANOTHER with the arrow, then talk
    .venv/bin/python -m core.harness.live_check --headed         # watch it (and hear KB Assistant)

Starts a throwaway harness (temporary config, stand-in `claude` CLI) on a spare port, so your real
harness and chats are untouched. It starts its own LiveKit server on this Mac on ports 17880-17882
(KB_LIVEKIT_PORT_BASE), beside the real harness's. Cloud: it uses your
real keys from ~/.config/kb-harness/livekit.json, so each run spends a few seconds of LiveKit and
ElevenLabs.
Chrome runs with its DEFAULT autoplay policy and GO LIVE is pressed with a real mouse event, as a
person would; the microphone is a spoken WAV made with `say` (`--use-file-for-fake-audio-capture`;
macOS also needs `--disable-features=AudioServiceSandbox` for Chrome to read the file).

Stages checked, in order: worker up; call connected; KB Assistant joined; KB Assistant's audio actually
playing in the page (not blocked by autoplay); your speech transcribed; the turn reached the chat;
the acknowledgment/brief spoken back. Exit 0 = all passed. Browser and worker logs are printed on
failure. Everything temporary is deleted at the end.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import wave
from pathlib import Path

import websockets

from .config import HarnessConfig
from .ui_check import CDP, NO_CODE_SIGN_CLONE, find_chrome, free_port, make_config, wait_http

PHRASE = "Hello KB Assistant. What is in this repository?"
GENERAL_PHRASE = "What is the tallest mountain in the world?"
COMMAND_PHRASE = "KB Assistant, start a new chat in plan mode."
STATE_JS = """(() => { const x = HermesLive._state();
  const els = [...document.querySelectorAll('audio.lv-audio')];
  return { room: x.room, connecting: x.connecting, agent: x.agentState, blocked: x.audioBlocked,
           playing: els.some(e => !e.paused && e.currentTime > 0), audios: els.length,
           lines: x.lines.map(l => l.who + ': ' + l.text), sid: x.liveSid, rooms: x.roomsOpened || 0, route: x.route || '' }; })()"""
TALK = "#tab-voice .vp-talk"
SWAP = "#tab-voice .vp-engine-slot .lv-swap-btn"
# The maintainer's Firefox: LiveKit Cloud's signaling answers, its media never connects.
HANG_CLOUD_JS = """(() => { const O = LivekitClient.Room;
  class HangCloud extends O { constructor(...a) { super(...a); const c = this.connect;
    this.connect = (url, ...rest) => /livekit\\.cloud/.test(url) ? new Promise(() => {}) : c(url, ...rest); } }
  LivekitClient.Room = HangCloud; return LivekitClient.Room === HangCloud; })()"""


def make_wav(dir_: Path, phrase: str = PHRASE) -> Path:
    raw = dir_ / "raw.wav"
    subprocess.run(["say", "-o", str(raw), "--data-format=LEI16@48000", phrase], check=True)
    with wave.open(str(raw)) as r:
        p, data = r.getparams(), r.readframes(r.getnframes())
    out = dir_ / "mic.wav"
    pad = b"\0" * p.sampwidth * p.nchannels * p.framerate
    with wave.open(str(out), "wb") as w:  # 3 s silence, the phrase, 25 s silence (Chrome loops it)
        w.setparams(p)
        w.writeframes(pad * 3 + data + pad * 25)
    return out


async def real_click(cdp: CDP, selector: str) -> None:
    """A trusted mouse click (gives the page user activation, unlike element.click())."""
    box = await cdp.js(f"(() => {{ const r = document.querySelector({json.dumps(selector)}).getBoundingClientRect(); "
                       f"return [r.left + r.width / 2, r.top + r.height / 2]; }})()")
    for kind in ("mousePressed", "mouseReleased"):
        await cdp.send("Input.dispatchMouseEvent", type=kind, x=box[0], y=box[1], button="left", clickCount=1)


class Checks:
    def __init__(self):
        self.failed = 0

    def ok(self, cond: bool, name: str, detail: str = "") -> bool:
        print(f"  {'PASS' if cond else 'FAIL'}  {name}{(' — ' + detail) if detail else ''}")
        self.failed += 0 if cond else 1
        return cond


async def wait_for(cdp: CDP, pred, timeout: float, log: list):
    end = time.monotonic() + timeout
    last = None
    while time.monotonic() < end:
        s = await cdp.js(STATE_JS)
        snap = json.dumps(s)
        if snap != last:
            log.append(snap)
            last = snap
        if pred(s):
            return s
        await asyncio.sleep(0.5)
    return await cdp.js(STATE_JS)


async def run(args) -> int:
    tmp = Path(tempfile.mkdtemp(prefix="kb-live-check-"))
    cfg_dir, prof = tmp / "cfg", tmp / "chrome"
    pw = secrets.token_urlsafe(12)
    make_config(cfg_dir, pw)
    c = HarnessConfig(config_dir=cfg_dir)
    start_engine = ("cloud" if args.engine == "local" else "local") if args.pick else args.engine
    args.general = args.general or args.general_all
    c.data["livekit"] = {"engine": start_engine, "general": bool(args.general)}
    c.save()
    phrase = args.say if args.say else PHRASE if args.general_all else GENERAL_PHRASE if args.general else COMMAND_PHRASE if args.command else PHRASE
    if args.idle:  # nothing said at all
        wav = tmp / "mic.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000)
            w.writeframes(b"\0" * 2 * 48000 * 40)
    else:
        wav = make_wav(tmp, phrase)
    port, cport = free_port(), free_port()
    srv = subprocess.Popen([sys.executable, "-m", "core.harness.server", "--config-dir", str(cfg_dir),
                            "serve", "--port", str(port)],
                           stdout=open(tmp / "server.log", "w"), stderr=subprocess.STDOUT,
                           env=dict(os.environ, KB_LIVEKIT_PORT_BASE="17880", KB_LIVE_AGENT_NAME="kb-harness-check"))
    flags = [f"--remote-debugging-port={cport}", f"--user-data-dir={prof}", "--no-first-run",
             "--no-default-browser-check", "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
             f"--use-file-for-fake-audio-capture={wav.resolve()}", f"--disable-features=AudioServiceSandbox,{NO_CODE_SIGN_CLONE}",
             "--window-size=1280,900"]
    if not args.headed:
        flags.insert(0, "--headless=new")
    chrome = subprocess.Popen([find_chrome(None), *flags, "about:blank"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base, checks, log = f"http://127.0.0.1:{port}", Checks(), []
    try:
        wait_http(base + "/api/auth/status", 40)
        wait_http(f"http://127.0.0.1:{cport}/json/version", 20)
        page = next(t for t in json.loads(urllib.request.urlopen(f"http://127.0.0.1:{cport}/json/list").read())
                    if t["type"] == "page")
        async with websockets.connect(page["webSocketDebuggerUrl"], max_size=1 << 26) as ws:
            cdp = CDP(ws)
            for d in ("Page", "Runtime", "Log"):
                await cdp.send(f"{d}.enable")
            await cdp.goto(base + "/")
            await cdp.js("fetch('/api/auth/login', {method: 'POST', headers: {'Content-Type': 'application/json'}, "
                         f"body: JSON.stringify({{password: {json.dumps(pw)}, totp_code: ''}})}}).then(r => r.ok)")
            await cdp.goto(base + "/")
            await cdp.wait_js("!!(window.KBApp && KBApp.sessions && document.querySelector('#lv-card .lv-head'))", 30)
            await cdp.js("(KBDock.applyPreset ? KBDock.applyPreset('Chat') : 0, KBDock.show('voice'), true)")
            other = ""
            for _ in range(40 if args.switch else 0):  # the page loads its config after sign-in
                try:
                    other = await cdp.js("KBApp.createSession({ title: 'Other chat' }).then(s => s.id)")
                    break
                except RuntimeError:
                    await asyncio.sleep(0.5)
            picked_sid, main_sid = "", ""
            if args.existing:  # the maintainer's case: a main chat open, another picked with the arrow
                for _ in range(40):
                    try:
                        main_sid = await cdp.js("KBApp.createSession({ title: 'Main chat' }).then(s => s.id)")
                        break
                    except RuntimeError:
                        await asyncio.sleep(0.5)
                picked_sid = await cdp.js("KBApp.createSession({ title: 'Pick me' }).then(s => s.id)")
                await cdp.js("KBApp.createSession({ title: 'Newest chat' }).then(s => s.id)")
                await cdp.js(f"KBApp.openChat({json.dumps(main_sid)}).then(() => true)")
            if args.pick:  # what the maintainer does: one tap on the Local/Cloud switch, then Make default
                # after the app has booted (its loader covers the page) and the card knows the engine
                await cdp.wait_js("!!(HermesLive._state().status) && !document.querySelector('#boot-loader:not(.hidden)')", 30)
                await cdp.js(f"(document.querySelector({json.dumps(SWAP)}).scrollIntoView(), true)")
                await asyncio.sleep(0.3)
                await real_click(cdp, SWAP)
                await asyncio.sleep(0.5)
                now = await cdp.js("HermesLive.engine()")
                checks.ok(now == args.engine, f"one tap on the switch swapped to {args.engine}", now)
                await real_click(cdp, "#tab-voice .lv-make-default")
                await asyncio.sleep(1)
                server_engine = await cdp.js("KBApp.api('/api/livekit/status').then(s => s.engine)")
                checks.ok(server_engine == args.engine, "Make default saved it", f"server default: {server_engine}")
            st = {}
            for _ in range(90):
                st = await cdp.js("KBApp.api('/api/livekit/status')")
                if ((st.get("engines") or {}).get(args.engine) or {}).get("ready"):
                    st["active"] = True
                    break
                await asyncio.sleep(1)
            eng = (st.get("engines") or {}).get(args.engine, {})
            detail = "; ".join(eng.get("problems") or []) or st.get("worker", {}).get("last_error", "") \
                or (eng.get("server") or {}).get("last_error", "")
            if not detail and not st.get("active"):
                detail = json.dumps({k: st.get(k) for k in ("engine", "active", "starting", "worker")})[:400] + \
                    " server=" + json.dumps((eng.get("server") or {}))[:200]
            if not checks.ok(bool(st.get("active")), f"{args.engine} engine up", detail):
                return 1
            await asyncio.sleep(1)  # "active" already means the worker registered
            await cdp.js("(HermesLive.refresh(), true)")
            await cdp.wait_js(f"HermesLive.engine() === {json.dumps(args.engine)}", 10)
            if args.fallback:
                await cdp.wait_js("!!window.LivekitClient", 20)
                await cdp.js(HANG_CLOUD_JS)
            if not args.existing:
                await cdp.js("(KBDock.show('voice'), document.querySelector('#lv-card .lv-dot.new').click(), "
                             "document.getElementById('lv-card').scrollIntoView(), true)")
            if args.existing:
                await cdp.js("(KBDock.show('voice'), document.getElementById('lv-card').scrollIntoView(), true)")
                for _ in range(6):
                    title = await cdp.js("document.querySelector('#lv-card .lv-chat-title').textContent.trim()")
                    if title == "Pick me":
                        break
                    await real_click(cdp, "#lv-card .lv-next")
                    await asyncio.sleep(0.3)
                checks.ok(title == "Pick me", "the arrow picked the other chat", title)
            if args.switch:  # a conversation: stay on the line after the first answer
                await cdp.js("(() => { const c = document.querySelector('#tab-voice .vp-stay'); if (!c.checked) c.click(); return c.checked; })()")
            chats_before = await cdp.js("KBApp.api('/api/sessions').then(d => d.sessions.length)")
            if args.camera:
                await real_click(cdp, "#lv-card .lv-cam")
            await cdp.js(f"(document.querySelector({json.dumps(TALK)}).scrollIntoView(), true)")
            await asyncio.sleep(0.2)
            await real_click(cdp, TALK)
            if args.double_tap:
                for _ in range(2):
                    await asyncio.sleep(0.15)
                    await real_click(cdp, TALK)
            s = await wait_for(cdp, lambda s: s["room"] and not s["connecting"], 25, log)
            checks.ok(s["room"], "call connected", f"route: {s.get('route')}")
            if args.fallback:
                checks.ok(s.get("route") == "local", "LiveKit Cloud hung, so the call moved to this Mac's server", s.get("route"))
            elif args.engine == "cloud":
                checks.ok(s.get("route") == "cloud", "the Cloud call runs in a LiveKit Cloud room", s.get("route"))
            if args.double_tap:
                await asyncio.sleep(3)
                n = await cdp.js("HermesLive._state().roomsOpened")
                checks.ok(n == 1, "double tap opened one call", f"{n} rooms opened")
            s = await wait_for(cdp, lambda s: s["agent"] in ("listening", "speaking", "thinking"), 25, log)
            checks.ok(s["agent"] in ("listening", "speaking", "thinking"), "KB Assistant joined", s["agent"])
            if args.idle:
                t_idle = time.monotonic()
                s = await wait_for(cdp, lambda s: not s["room"] and not s["connecting"], 30, log)
                checks.ok(not s["room"], "nothing said: the call hung up by itself", f"after {time.monotonic() - t_idle:.0f} s")
                checks.ok(not cdp.errors, "no page errors", "; ".join(cdp.errors[:5]))
                return 1 if checks.failed else 0
            if args.fallback:
                wl = (cfg_dir / "logs" / "livekit_worker.log").read_text(errors="replace")
                checks.ok("engine cloud on the local server" in wl, "this Mac's worker ran the Cloud voice (ElevenLabs)")
            s = await wait_for(cdp, lambda s: s["playing"], 15, log)
            checks.ok(s["playing"] and not s["blocked"], "KB Assistant's audio is playing (not blocked by autoplay)",
                      f"blocked={s['blocked']} audios={s['audios']}")
            key = args.say.split()[-1].strip("?.!").lower() if args.say else "repository" if args.general_all else "mountain" if args.general else "plan" if args.command else "repository"
            s = await wait_for(cdp, lambda s: any(l.startswith("you: ") and key in l.lower() for l in s["lines"]), 45, log)
            checks.ok(any(l.startswith("you: ") and key in l.lower() for l in s["lines"]), "your speech transcribed",
                      next((l for l in s["lines"] if l.startswith("you: ")), ""))
            if args.command:
                s = await wait_for(cdp, lambda s: bool(s["sid"]), 20, log)
                info = await cdp.js(f"KBApp.api('/api/sessions/{s['sid']}').then(d => [d.session.mode, d.messages.length])") if s["sid"] else None
                checks.ok(bool(info) and info[0] == "plan" and info[1] == 0, "spoken command started an empty plan-mode chat", str(info))
                s = await wait_for(cdp, lambda s: any("plan mode" in l for l in s["lines"] if l.startswith("hermes: ")), 15, log)
                checks.ok(any("plan mode" in l for l in s["lines"] if l.startswith("hermes: ")), "KB Assistant confirmed it")
                await cdp.js("HermesLive.hangUp().then(() => true)")
                await asyncio.sleep(1)
                checks.ok(not cdp.errors, "no page errors", "; ".join(cdp.errors[:5]))
                return 1 if checks.failed else 0
            if args.general:
                s = await wait_for(cdp, lambda s: sum(l.startswith("hermes: ") for l in s["lines"]) >= 2, 30, log)
                await asyncio.sleep(8)  # let the answer finish streaming
                s = await cdp.js(STATE_JS)
                answer = [l for l in s["lines"] if l.startswith("hermes: ")][1:]
                real = bool(answer) and (args.general_all or args.say or "everest" in " ".join(answer).lower())
                checks.ok(real, "Gemini answered the general question", (answer[0][:160] if answer else ""))
                chats = await cdp.js("KBApp.api('/api/sessions').then(d => d.sessions.length)")
                checks.ok(chats == chats_before, "it skipped the harness (no chat started)", f"{chats_before} -> {chats} chats")
                s = await wait_for(cdp, lambda s: not s["room"] and not s["connecting"], 20, log)
                checks.ok(not s["room"], "after Gemini's answer the call hung up by itself")
                await cdp.js("HermesLive.hangUp().then(() => true)")
                await asyncio.sleep(1)
                checks.ok(not cdp.errors, "no page errors", "; ".join(cdp.errors[:5]))
                return 1 if checks.failed else 0
            # "+ New chat" starts the chat on the first request, so its id appears a moment later.
            s = await wait_for(cdp, lambda s: bool(s["sid"]), 30, log)
            sid = s["sid"]
            if args.existing:
                checks.ok(sid == picked_sid, "the call targets the picked chat", f"sid={sid} picked={picked_sid} main={main_sid}")
                sid = picked_sid
            msgs = []
            for _ in range(40):
                msgs = await cdp.js(f"KBApp.api('/api/sessions/{sid}').then(d => d.messages.map(m => m.role + ': ' + m.content))") if sid else []
                if any(m.startswith("assistant") for m in msgs):
                    break
                await asyncio.sleep(0.5)
            checks.ok(any(m.startswith("user: ") for m in msgs), "the turn reached the chat")
            def replied(s):  # a spoken line after your words (ack and/or brief; an identical brief isn't repeated)
                i = next((n for n, l in enumerate(s["lines"]) if l.startswith("you: ")), None)
                return i is not None and any(l.startswith("hermes: ") for l in s["lines"][i + 1:])
            s = await wait_for(cdp, replied, 20, log)
            checks.ok(replied(s), "the reply was spoken back")
            if not args.switch:  # the default: one request per TALK, like the old local voice
                s = await wait_for(cdp, lambda s: not s["room"] and not s["connecting"], 20, log)
                checks.ok(not s["room"], "after the answer the call hung up by itself")
                await asyncio.sleep(2)  # the page flushes its call log on hang-up
                cl = (cfg_dir / "logs" / "livekit_client.log").read_text(errors="replace")
                checks.ok('"why": "turn-ended"' in cl, "the mic stopped listening once you finished speaking")
            if args.existing:
                mm = await cdp.js(f"KBApp.api('/api/sessions/{main_sid}').then(d => d.messages.length)")
                checks.ok(mm == 0, "nothing went to the chat that was open", f"{mm} messages in Main chat")
            if args.repeat:  # the maintainer's case: a second call must not ask for the mic again
                await cdp.js("HermesLive.hangUp().then(() => true)")
                await asyncio.sleep(1.5)
                paused = await cdp.js("KBMic.stream.getAudioTracks()[0].enabled === false && KBMic.users.size === 0")
                checks.ok(bool(paused), "between calls the shared mic is paused, not closed")
                # (this checks the mic, not hang-up: keep the line open until the looped phrase plays)
                await cdp.js("(() => { const c = document.querySelector('#tab-voice .vp-stay'); if (!c.checked) c.click(); return c.checked; })()")
                await real_click(cdp, TALK)
                s = await wait_for(cdp, lambda s: s["room"] and not s["connecting"] and s["agent"] in ("listening", "speaking", "thinking"), 30, log)
                checks.ok(s["room"], "second call connected")
                s = await wait_for(cdp, lambda s: any(l.startswith("you: ") for l in s["lines"]), 60, log)
                checks.ok(any(l.startswith("you: ") for l in s["lines"]), "the second call hears you", next((l for l in s["lines"] if l.startswith("you: ")), ""))
                opens = await cdp.js("KBMic.opens")
                checks.ok(opens == 1, "the microphone was opened (permission asked) once for both calls", f"{opens} opens")
            if args.camera:
                checks.ok(any("[KB-HARNESS CAMERA]" in m for m in msgs), "camera frame reached the chat")
            if args.switch:
                await cdp.js("(KBDock.show('voice'), document.querySelector('#lv-card .lv-next').click(), true)")
                title = await cdp.js("document.querySelector('#lv-card .lv-chat-title').textContent.trim()")
                om = []
                for _ in range(80):
                    om = await cdp.js(f"KBApp.api('/api/sessions/{other}').then(d => d.messages.map(m => m.role))")
                    if "assistant" in om:
                        break
                    await asyncio.sleep(0.5)
                checks.ok("assistant" in om, "mid-call switch sent the next turn to the new chat", title)
            await cdp.js("HermesLive.hangUp().then(() => true)")
            await asyncio.sleep(1)
            checks.ok(not cdp.errors, "no page errors", "; ".join(cdp.errors[:5]))
    finally:
        chrome.terminate()
        srv.terminate()
        try:
            srv.wait(15)
        except subprocess.TimeoutExpired:
            srv.kill()
        # A harness killed before its shutdown hook leaves its LiveKit server/worker behind.
        for name in ("livekit_server.pid", "livekit_worker.pid"):
            try:
                pid = int((cfg_dir / name).read_text().strip())
                subprocess.run(["kill", str(pid)], capture_output=True)
            except (OSError, ValueError):
                pass
        if checks.failed or args.logs:
            print("--- page state timeline ---")
            for line in log[-25:]:
                print(" ", line[:300])
            for name in ("livekit_worker.log", "livekit_worker_cloud.log", "livekit_server.log", "livekit_client.log"):
                p = cfg_dir / "logs" / name
                if p.exists():
                    print(f"--- {name} (tail) ---")
                    for line in p.read_text(errors="replace").splitlines()[-30:]:
                        print(" ", line[:300])
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{'all passed' if not checks.failed else f'{checks.failed} failed'}")
    return 1 if checks.failed else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--camera", action="store_true")
    ap.add_argument("--switch", action="store_true")
    ap.add_argument("--double-tap", action="store_true")
    ap.add_argument("--general", action="store_true")
    ap.add_argument("--logs", action="store_true", help="print the worker and page logs even when every check passes")
    ap.add_argument("--say", help="what the caller says instead of the flow's own phrase")
    ap.add_argument("--command", action="store_true")
    ap.add_argument("--pick", action="store_true")
    ap.add_argument("--existing", action="store_true")
    ap.add_argument("--fallback", action="store_true")
    ap.add_argument("--repeat", action="store_true")
    ap.add_argument("--idle", action="store_true")
    ap.add_argument("--general-all", action="store_true", help="General on: even a chat-sounding request goes to Gemini")
    ap.add_argument("--engine", choices=("local", "cloud"), default="local")
    ap.add_argument("--headed", action="store_true")
    return asyncio.run(run(ap.parse_args()))


if __name__ == "__main__":
    sys.exit(main())
