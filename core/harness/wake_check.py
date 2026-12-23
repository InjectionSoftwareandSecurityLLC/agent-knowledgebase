"""Accuracy check for the on-device wake word (static/wake_local.js), macOS only.

    .venv/bin/python -m core.harness.wake_check            # 6 voices, both wake phrases
    .venv/bin/python -m core.harness.wake_check --voices Daniel Tara

Synthesizes speech with macOS `say` (each voice "trains" KB Assistant and Hey KB Assistant from 3
takes at different speeds, then is tested on a 4th speed, on its default-speed phrases and
on look-alike decoys), feeds it through the real wake_local.js in headless Chrome, and
also plays one recording through the AudioWorklet at 48 kHz (offline render) to cover the
resampling path. Exit 0 = every trained phrase detected and no false alarms.
Synthetic voices are a proxy: real use is one person training with their own voice.
Needs the assets from `python -m core.harness.voice_assets`.
"""
from __future__ import annotations

import argparse
import asyncio
import functools
import http.server
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.request
from pathlib import Path

import websockets

from . import voice_assets
from .ui_check import CDP, CHROME_NO_CLONE_FLAG, find_chrome, free_port, wait_http

STATIC = Path(__file__).resolve().parent / "static"
PHRASES = [("KB Assistant", "hermes"), ("Hey KB Assistant", "heyhermes")]
# (text, contains a wake phrase?)
TESTS = [("KB Assistant", True), ("Hey KB Assistant", True), ("KB Assistant, what time is it", True),
         ("her message arrived", False), ("herpes", False), ("thermos", False), ("Hey there, how are you", False),
         ("Germany", False), ("the meeting is at noon", False), ("Hermosa beach", False), ("her mess", False), ("hey Jarvis", False)]
TRAIN_RATES = (140, 170, 205)
TEST_RATE = 185

HELPERS = r"""
window.wav = async (u) => { const b = await (await fetch(u)).arrayBuffer(); const v = new DataView(b); let o = 12;
  while (o < b.byteLength) { const id = String.fromCharCode(v.getUint8(o), v.getUint8(o+1), v.getUint8(o+2), v.getUint8(o+3));
    const n = v.getUint32(o + 4, true); if (id === 'data') return new Int16Array(b.slice(o + 8, o + 8 + n)); o += 8 + n + (n & 1); }
  throw new Error('no data chunk'); };
window.pad = (a, pre, post, noise) => { const n = Math.round(16000 * pre), m = Math.round(16000 * post);
  const o = new Float32Array(n + a.length + m); let s = 12345;
  const r = () => { let t = 0; for (let i = 0; i < 6; i++) { s = (s * 1103515245 + 12345) & 0x7fffffff; t += s / 0x7fffffff; } return (t - 3) * noise / 0.707; };
  for (let i = 0; i < o.length; i++) o[i] = r(); for (let i = 0; i < a.length; i++) o[n + i] += a[i]; return o; };
window.rec = async (u) => { KBWake._beginRecord(); await KBWake.feed(pad(await wav(u), 1.0, 0.3, 60)); return KBWake._endRecord(); };
window.probe = async (u) => { KBWake._reset(); const hits = []; await KBWake.feed(pad(await wav(u), 1.0, 0.8, 120), (h) => hits.push(h)); return { hits: hits.length, min: KBWake._minSeen }; };
true
"""


def synth(out: Path, voices: list[str]) -> None:
    jobs = []
    for v in voices:
        for phrase, slug in PHRASES:
            for r in (*TRAIN_RATES, TEST_RATE):
                jobs.append(["say", "-v", v, "-r", str(r), "--data-format=LEI16@16000", "-o", str(out / f"{v}_{slug}_{r}.wav"), phrase])
        for i, (text, _) in enumerate(TESTS):
            jobs.append(["say", "-v", v, "--data-format=LEI16@16000", "-o", str(out / f"{v}_t{i}.wav"), text])
    procs = []
    for j in jobs:
        procs.append(subprocess.Popen(j))
        if len(procs) >= 12:
            for p in procs:
                p.wait()
            procs = []
    for p in procs:
        p.wait()


def loop_wav(out: Path, voice: str) -> None:
    """2 s noise + KB Assistant + 2 s + 'herpes' + 2 s, as one 16 kHz file for the worklet test."""
    import wave
    import random
    rnd = random.Random(1)

    def pcm(p):
        w = wave.open(str(p))
        return w.readframes(w.getnframes())

    def noise(sec):
        return b"".join(int(rnd.gauss(0, 40)).to_bytes(2, "little", signed=True) for _ in range(int(16000 * sec)))
    data = noise(2) + pcm(out / f"{voice}_hermes_{TEST_RATE}.wav") + noise(2) + pcm(out / f"{voice}_t4.wav") + noise(2)
    w = wave.open(str(out / "loop.wav"), "wb")
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(data); w.close()


async def run(root: Path, port_http: int, voices: list[str]) -> int:
    port = free_port()
    prof = tempfile.mkdtemp(prefix="kb-wake-chrome-")
    proc = subprocess.Popen([find_chrome(None), "--headless=new", "--mute-audio", CHROME_NO_CLONE_FLAG, f"--remote-debugging-port={port}",
                             f"--user-data-dir={prof}", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    bad = 0
    try:
        wait_http(f"http://127.0.0.1:{port}/json/version", 20)
        page = next(t for t in json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list").read()) if t["type"] == "page")
        async with websockets.connect(page["webSocketDebuggerUrl"], max_size=1 << 26) as ws:
            c = CDP(ws)
            for d in ("Page", "Runtime", "Log"):
                await c.send(f"{d}.enable")
            await c.goto(f"http://127.0.0.1:{port_http}/index.html")
            await c.send("Runtime.evaluate", expression=HELPERS)
            await c.js("KBWake.load().then(() => true)")
            tp = fn = fp = 0
            worst_pos, best_neg = 0.0, 9.0
            for v in voices:
                for phrase, slug in PHRASES:
                    r = await c.js(f"(async () => {{ const recs = []; for (const r of {list(TRAIN_RATES)}) recs.push(await rec('/a/{v}_{slug}_' + r + '.wav')); return KBWake.enroll('{phrase}', recs); }})()")
                    if not r.get("ok"):
                        print(f"  {v}: enroll {phrase} failed: {r}")
                        bad += 1
                line = []
                for phrase, slug in PHRASES:
                    h = await c.js(f"probe('/a/{v}_{slug}_{TEST_RATE}.wav')")
                    ok = h["hits"] > 0
                    tp += ok; fn += not ok
                    worst_pos = max(worst_pos, h["min"])
                    line.append(f"{phrase}@{TEST_RATE}:{'hit' if ok else 'MISS'}({h['min']:.3f})")
                for i, (text, pos) in enumerate(TESTS):
                    h = await c.js(f"probe('/a/{v}_t{i}.wav')")
                    if not pos:
                        best_neg = min(best_neg, h["min"])
                        if h["hits"]:
                            fp += 1
                            line.append(f"FALSE ALARM '{text}'({h['min']:.3f})")
                print(f"  {v:9s} " + " ".join(line))
                await c.js("(KBWake.forget('KB Assistant's), KBWake.forget('Hey KB Assistant's), true)")
            print(f"trained phrase at a new speed: {tp}/{tp + fn} detected (worst distance {worst_pos:.3f})")
            print(f"decoys: {fp} false alarm(s) in {len(voices) * sum(1 for _, p in TESTS if not p)} (closest {best_neg:.3f}); threshold {await c.js('KBWake.threshold')}")
            # Worklet path: 48 kHz offline render of noise + KB Assistant + noise + herpes.
            v = voices[0]
            await c.js(f"(async () => {{ const recs = []; for (const r of {list(TRAIN_RATES)}) recs.push(await rec('/a/{v}_hermes_' + r + '.wav')); return KBWake.enroll('KB Assistant's, recs); }})()")
            hits = await c.js("""(async () => { window.wh = []; KBWake._reset(); const ab = await (await fetch('/a/loop.wav')).arrayBuffer();
              const ctx = await KBWake._startWithSource((h) => wh.push(h.phrase), async (ctx) => { const b = await ctx.decodeAudioData(ab);
                const s = ctx.createBufferSource(); s.buffer = b; s.start(); return s; }, () => new OfflineAudioContext(1, 48000 * 8, 48000));
              await ctx.startRendering(); while (!KBWake._idle()) await new Promise(r => setTimeout(r, 100)); KBWake.stop(); return wh; })()""")
            wk_ok = hits == ["KB Assistant"]
            print(f"worklet 48 kHz path: {hits} ({'ok' if wk_ok else 'expected exactly one KB Assistant'})")
            # Same recording on a stream with a large DC offset (a post-call mic): the tap's DC
            # blocker must strip it so detection still works.
            dc_hits = await c.js("""(async () => { window.wh = []; KBWake._reset(); const ab = await (await fetch('/a/loop.wav')).arrayBuffer();
              const ctx = await KBWake._startWithSource((h) => wh.push(h.phrase), async (ctx) => { const b = await ctx.decodeAudioData(ab);
                const g = ctx.createGain();
                const s = ctx.createBufferSource(); s.buffer = b; s.connect(g); s.start();
                const c = ctx.createConstantSource(); c.offset.value = 0.4; c.connect(g); c.start(); return g; }, () => new OfflineAudioContext(1, 48000 * 8, 48000));
              await ctx.startRendering(); while (!KBWake._idle()) await new Promise(r => setTimeout(r, 100)); KBWake.stop(); return wh; })()""")
            dc_ok = dc_hits == ["KB Assistant"]
            print(f"worklet 48 kHz path with DC offset: {dc_hits} ({'ok' if dc_ok else 'expected exactly one KB Assistant'})")
            errs = [e for e in c.errors if "favicon" not in e]
            if errs:
                print("page errors:", errs[:5])
            bad += fn + fp + (not wk_ok) + (not dc_ok) + len(errs)
    finally:
        proc.terminate()
        shutil.rmtree(prof, ignore_errors=True)
    return bad


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--voices", nargs="+", default=["Daniel", "Samantha", "Fred", "Tara", "Karen", "Rishi"])
    args = ap.parse_args(argv)
    if sys.platform != "darwin" or not shutil.which("say"):
        print("wake_check needs macOS `say`"); return 2
    if not voice_assets.available():
        print("run `python -m core.harness.voice_assets` first"); return 2
    root = Path(tempfile.mkdtemp(prefix="kb-wake-check-"))
    try:
        (root / "static").mkdir()
        for n in ("wake_local.js", "wake_worklet.js", "vendor"):
            (root / "static" / n).symlink_to(STATIC / n)
        (root / "a").mkdir()
        (root / "index.html").write_text('<!doctype html><script src="/static/wake_local.js"></script>')
        print(f"synthesizing speech for {len(args.voices)} voices…")
        synth(root / "a", args.voices)
        loop_wav(root / "a", args.voices[0])

        class Quiet(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *a):
                pass
        hp = free_port()
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", hp), functools.partial(Quiet, directory=str(root)))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            bad = asyncio.run(run(root, hp, args.voices))
        finally:
            srv.shutdown()
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("PASS" if bad == 0 else f"FAIL ({bad})")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
