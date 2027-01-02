"""Automated UI checks for the KB harness: a disposable server driven by headless Chrome.

    .venv/bin/python -m core.harness.ui_check                       # every ui_checks/*.json, desktop + phone
    .venv/bin/python -m core.harness.ui_check STEPS.json --phone     # one step file, phone only
    .venv/bin/python -m core.harness.ui_check --desktop --out /tmp/shots

Each run starts a throwaway harness on a spare localhost port with a temporary config
(random password, no TOTP, your real config untouched), opens it in headless Chrome over
the DevTools protocol (desktop 1440x900, or real phone emulation: 390x844, touch, mobile
UA), logs in, waits for the app to boot, then runs the step list. Every step result and
every page error (uncaught exceptions, console errors) is printed. Exit 0 = all passed.
Everything is shut down and deleted at the end; screenshots go to --out if given.

Step file: a JSON list. Each step is an object with one action key plus optional "name":
  {"eval": "JS expression", "expect": <value>}  pass if the result equals expect
                                                 (no expect: pass if truthy)
  {"wait": "JS expression", "timeout": 10}       poll until truthy
  {"click": "CSS selector"}                      element.click()
  {"type": "CSS selector", "text": "..."}        set value + fire input event
  {"sleep": 0.5}
  {"reload": true}                               reload and wait for boot again
  {"screenshot": "name.png"}                     written to --out (skipped without it)
  {"only": "phone" | "desktop", ...}             run this step on one form factor only
  {"page_errors": {"status of 428": 2}}          errors the steps cause on purpose: exactly this many
                                                 containing the text; any other error still fails
JS runs in the page with `await` allowed (it's wrapped in an async function body that
returns the expression).
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import itertools
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import websockets

from .auth import hash_password
from .config import AUTO_ENABLE_ON_DETECT, HarnessConfig

HERE = Path(__file__).resolve().parent
STEPS_DIR = HERE / "ui_checks"
CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
]
# macOS Chrome copies its whole app bundle (~1.5 GB) into $TMPDIR/../X/com.google.Chrome.code_sign_clone
# at every launch and leaves it behind even on a clean exit. This switch stops the copy. Chrome reads only
# the LAST --disable-features switch, so a launch that disables other features must list this name there too.
NO_CODE_SIGN_CLONE = "MacAppCodeSignClone"
CHROME_NO_CLONE_FLAG = f"--disable-features={NO_CODE_SIGN_CLONE}"
PHONE = {"width": 390, "height": 844, "deviceScaleFactor": 3, "mobile": True}
DESKTOP = {"width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False}
PHONE_UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 "
            "(KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1")
BOOTED_JS = ("!!document.getElementById('app-shell') && !document.getElementById('app-shell').classList.contains('hidden')"
             " && document.getElementById('boot-loader').classList.contains('hidden')")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def find_chrome(explicit: str | None) -> str:
    for c in ([explicit] if explicit else []) + CHROME_CANDIDATES:
        if c and (Path(c).exists() or shutil.which(c)):
            return c if Path(c).exists() else shutil.which(c)
    sys.exit("ui_check: Chrome/Chromium not found (pass --chrome PATH)")


def wait_http(url: str, timeout: float) -> None:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            with urllib.request.urlopen(url, timeout=2):
                return
        except Exception:
            time.sleep(0.3)
    raise RuntimeError(f"timed out waiting for {url}")


class CDP:
    """Minimal Chrome DevTools Protocol client for one page target."""

    def __init__(self, ws):
        self.ws = ws
        self.ids = itertools.count(1)
        self.pending: dict[int, asyncio.Future] = {}
        self.errors: list[str] = []
        self.loaded = asyncio.Event()
        self.dialog: bool | None = None  # answer alert/confirm/prompt boxes: accept or dismiss; None leaves them open
        self.reader = asyncio.create_task(self._read())

    @classmethod
    async def connect(cls, port: int) -> "CDP":
        """The open page of the Chrome that listens on this port. `close()` it at the end."""
        raw = await asyncio.to_thread(lambda: urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=5).read())
        page = next(t for t in json.loads(raw) if t.get("type") == "page")
        cdp = cls(await websockets.connect(page["webSocketDebuggerUrl"], max_size=64 * 1024 * 1024))
        for dom in ("Page", "Runtime", "Log"):
            await cdp.send(f"{dom}.enable")
        return cdp

    async def close(self) -> None:
        self.reader.cancel()
        await self.ws.close()

    async def _read(self):
        async for raw in self.ws:
            msg = json.loads(raw)
            if "id" in msg and msg["id"] in self.pending:
                self.pending.pop(msg["id"]).set_result(msg)
                continue
            method, p = msg.get("method"), msg.get("params", {})
            if method == "Runtime.exceptionThrown":
                d = p.get("exceptionDetails", {})
                self.errors.append("exception: " + (d.get("exception", {}).get("description") or d.get("text", "?")).splitlines()[0])
            elif method == "Runtime.consoleAPICalled" and p.get("type") == "error":
                self.errors.append("console.error: " + " ".join(str(a.get("value", a.get("description", ""))) for a in p.get("args", [])))
            elif method == "Log.entryAdded" and p.get("entry", {}).get("level") == "error":
                e = p["entry"]
                self.errors.append(f"log: {e.get('text', '')} {e.get('url', '')}".strip())
            elif method == "Page.loadEventFired":
                self.loaded.set()
            elif method == "Page.javascriptDialogOpening" and self.dialog is not None:
                self.answering = asyncio.create_task(self.send("Page.handleJavaScriptDialog", accept=self.dialog))

    async def send(self, method: str, **params):
        i = next(self.ids)
        fut = asyncio.get_running_loop().create_future()
        self.pending[i] = fut
        await self.ws.send(json.dumps({"id": i, "method": method, "params": params}))
        msg = await asyncio.wait_for(fut, 30)
        if "error" in msg:
            raise RuntimeError(f"{method}: {msg['error'].get('message')}")
        return msg.get("result", {})

    async def js(self, expr: str):
        res = await self.send("Runtime.evaluate", expression=f"(async () => ({expr}))()",
                              awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in res:
            d = res["exceptionDetails"]
            raise RuntimeError((d.get("exception", {}).get("description") or d.get("text", "JS error")).splitlines()[0])
        return res.get("result", {}).get("value")

    async def wait_js(self, expr: str, timeout: float = 10):
        end = time.monotonic() + timeout
        last = None
        while time.monotonic() < end:
            try:
                if await self.js(expr):
                    return True
            except RuntimeError as exc:
                last = exc
            await asyncio.sleep(0.2)
        raise RuntimeError(f"timed out after {timeout}s" + (f" ({last})" if last else ""))

    async def goto(self, url: str):
        self.loaded.clear()
        await self.send("Page.navigate", url=url)
        await asyncio.wait_for(self.loaded.wait(), 30)


def make_config(cfg_dir: Path, password: str) -> None:
    cfg = HarnessConfig(config_dir=cfg_dir)
    pw_hash, salt = hash_password(password)
    cfg.data["auth"].update({"password_hash": pw_hash, "password_salt": salt, "initialized": True,
                             "totp_enabled": False})
    ad = cfg.data.setdefault("adapters", {})
    ad["configured"] = True
    # Chat checks run against a stand-in `claude` that replays a fixed turn (no tokens, no network).
    ad["binary_overrides"] = dict(ad.get("binary_overrides") or {}, claude=str(STEPS_DIR / "fake_claude.py"),
                                 opencode=str(STEPS_DIR / "fake_opencode.py"))
    ad["auto_select"] = False
    ad["default_adapter"] = "claude"
    ad["enabled"] = ["claude", "opencode"]  # opencode: the quota stand-in in zquota.json
    # Already offered, so none is switched on when it's detected: chats would move to it, a real model, off the stand-ins.
    ad["auto_enabled"] = list(AUTO_ENABLE_ON_DETECT)
    mt = cfg.data.setdefault("maintenance", {})
    mt["overload_retry_delays"] = [1, 1, 1]  # zzbusy.json: retries in seconds, not 10/30/60
    mt["limit_recovery_poll"] = False  # no background pings against the stand-in CLIs
    cfg.save()


async def run_form(form: str, steps: list, base: str, password: str, chrome: str, out: Path | None) -> tuple[int, int]:
    port = free_port()
    profile = tempfile.mkdtemp(prefix="kb-ui-chrome-")
    proc = subprocess.Popen([chrome, "--headless=new", f"--remote-debugging-port={port}", f"--user-data-dir={profile}",
                             "--no-first-run", "--no-default-browser-check", "--disable-extensions",
                             "--mute-audio", "--hide-scrollbars", "--autoplay-policy=no-user-gesture-required", CHROME_NO_CLONE_FLAG,
                             "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    passed = failed = 0
    deliberate: dict[str, int] = {}
    try:
        wait_http(f"http://127.0.0.1:{port}/json/version", 20)
        targets = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list").read())
        page = next(t for t in targets if t.get("type") == "page")
        async with websockets.connect(page["webSocketDebuggerUrl"], max_size=64 * 1024 * 1024) as ws:
            cdp = CDP(ws)
            for dom in ("Page", "Runtime", "Log"):
                await cdp.send(f"{dom}.enable")
            metrics = PHONE if form == "phone" else DESKTOP
            await cdp.send("Emulation.setDeviceMetricsOverride", **metrics)
            if form == "phone":
                await cdp.send("Emulation.setTouchEmulationEnabled", enabled=True, maxTouchPoints=5)
                await cdp.send("Emulation.setUserAgentOverride", userAgent=PHONE_UA, platform="iPhone")

            async def login_and_boot():
                await cdp.goto(base + "/")
                ok = await cdp.js(f"fetch('/api/auth/login', {{method: 'POST', credentials: 'same-origin', "
                                  f"headers: {{'Content-Type': 'application/json'}}, body: JSON.stringify({{password: {json.dumps(password)}, totp_code: ''}})}}).then(r => r.ok)")
                if not ok:
                    raise RuntimeError("login failed")
                await cdp.goto(base + "/")
                await cdp.wait_js(BOOTED_JS, 30)

            async def touch():
                if form == "phone":  # a real user has touched the screen; until then the app may move to Voice
                    await cdp.js("document.dispatchEvent(new Event('pointerdown')), true")

            await login_and_boot()
            await touch()
            print(f"[{form}] booted {metrics['width']}x{metrics['height']}")
            for n, step in enumerate(steps, 1):
                if step.get("only") and step["only"] != form:
                    continue
                label = step.get("name") or next((f"{k} {str(v)[:70]}" for k, v in step.items() if k not in ("name", "only", "expect", "timeout", "text")), "?")
                try:
                    detail = ""
                    if "eval" in step:
                        val = await cdp.js(step["eval"])
                        ok = (val == step["expect"]) if "expect" in step else bool(val)
                        detail = f" -> {json.dumps(val)[:120]}"
                        if not ok:
                            raise RuntimeError(f"got {json.dumps(val)[:200]}" + (f", expected {json.dumps(step['expect'])}" if "expect" in step else ""))
                    elif "wait" in step:
                        await cdp.wait_js(step["wait"], float(step.get("timeout", 10)))
                    elif "click" in step:
                        if not await cdp.js(f"(el => el ? (el.click(), true) : false)(document.querySelector({json.dumps(step['click'])}))"):
                            raise RuntimeError("selector not found")
                    elif "type" in step:
                        sel, txt = json.dumps(step["type"]), json.dumps(step.get("text", ""))
                        if not await cdp.js(f"(el => el ? (el.value = {txt}, el.dispatchEvent(new Event('input', {{bubbles: true}})), true) : false)(document.querySelector({sel}))"):
                            raise RuntimeError("selector not found")
                    elif "page_errors" in step:
                        deliberate.update(step["page_errors"])
                    elif "sleep" in step:
                        await asyncio.sleep(float(step["sleep"]))
                    elif "reload" in step:
                        await cdp.goto(base + "/")
                        await cdp.wait_js(BOOTED_JS, 30)
                        await touch()
                    elif "screenshot" in step:
                        if out:
                            shot = await cdp.send("Page.captureScreenshot", format="png")
                            path = out / f"{form}_{step['screenshot']}"
                            path.write_bytes(base64.b64decode(shot["data"]))
                            detail = f" -> {path}"
                        else:
                            detail = " (skipped: no --out)"
                    else:
                        raise RuntimeError("unknown step")
                    passed += 1
                    print(f"  PASS {n:>2} {label}{detail}")
                except Exception as exc:
                    failed += 1
                    print(f"  FAIL {n:>2} {label}: {exc}")
            await asyncio.sleep(0.3)  # let late errors arrive
            errors = list(cdp.errors)
            for text, count in deliberate.items():
                hits = [e for e in errors if text in e]
                if len(hits) == count:
                    errors = [e for e in errors if e not in hits]
                else:
                    failed += 1
                    print(f"  FAIL    expected {count} page errors with {text!r}, got {len(hits)}")
            failed += len(errors)
            for e in errors:
                print(f"  PAGE ERROR {e[:300]}")
            cdp.reader.cancel()
    finally:
        proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
        shutil.rmtree(profile, ignore_errors=True)
    return passed, failed


async def main_async(args) -> int:
    # No file given: every step file in ui_checks/ (smoke first), run in one browser session.
    files = [Path(args.steps)] if args.steps else sorted(STEPS_DIR.glob("*.json"), key=lambda p: (p.name != "smoke.json", p.name))
    steps = [s for f in files for s in json.loads(f.read_text())]
    chrome = find_chrome(args.chrome)
    out = Path(args.out).resolve() if args.out else None
    if out:
        out.mkdir(parents=True, exist_ok=True)
    forms = ["phone"] if args.phone else ["desktop"] if args.desktop else ["desktop", "phone"]
    cfg_dir = Path(tempfile.mkdtemp(prefix="kb-ui-cfg-"))
    password = secrets.token_urlsafe(18)
    make_config(cfg_dir, password)
    env = dict(
        os.environ,
        KB_HARNESS_CONFIG_DIR=str(cfg_dir),
        CLAUDE_CONFIG_DIR=str(cfg_dir / "claude"),  # where the stand-in CLI keeps its subagents' chats
        KB_CLAUDE_MODEL_CATALOG=str(STEPS_DIR / "fixtures" / "claude_catalog.json"),
        KB_DISK_WARN_GB="1",  # suppress low-disk banner on machines under 20 GB free
    )
    log = open(cfg_dir / "server.log", "w")
    total_p = total_f = 0
    try:
        for form in forms:
            # Each form gets a fresh server process (same DB) so runtime cooldowns and
            # quota probes from the desktop run cannot leak into the phone checks.
            try:
                (cfg_dir / "quota_state.json").unlink()
            except FileNotFoundError:
                pass
            port = free_port()
            server = subprocess.Popen([sys.executable, "-m", "core.harness.server", "serve", "--host", "127.0.0.1", "--port", str(port)],
                                      cwd=str(HERE.parent.parent), env=env, stdout=log, stderr=subprocess.STDOUT)
            try:
                base = f"http://127.0.0.1:{port}"
                wait_http(base + "/api/auth/status", 30)
                p, f = await run_form(form, steps, base, password, chrome, out)
                total_p += p
                total_f += f
            finally:
                server.terminate()
                try:
                    server.wait(10)
                except subprocess.TimeoutExpired:
                    server.kill()
    except Exception as exc:
        total_f += 1
        print(f"ui_check: {exc}")
        log.flush()
        print("--- server log (tail) ---\n" + "".join((cfg_dir / "server.log").read_text().splitlines(True)[-30:]))
    finally:
        log.close()
        shutil.rmtree(cfg_dir, ignore_errors=True)
    print(f"\n{total_p} passed, {total_f} failed")
    return 0 if total_f == 0 else 1


async def _run_with_rev(rev: str, args) -> int:
    """Check out *rev* in a temporary worktree and run the checks there."""
    import subprocess as sp
    wt = Path(tempfile.mkdtemp(prefix="kb-ui-rev-"))
    try:
        sp.run(["git", "worktree", "add", "--detach", str(wt), rev],
               cwd=str(HERE.parent.parent), check=True, capture_output=True)
        # Run ui_check in the worktree (it needs to be cwd so the server finds its code).
        cmd = [sys.executable, "-m", "core.harness.ui_check"]
        if args.steps:
            cmd.append(args.steps)
        if args.phone:
            cmd.append("--phone")
        elif args.desktop:
            cmd.append("--desktop")
        if args.out:
            cmd.extend(["--out", args.out])
        if args.chrome:
            cmd.extend(["--chrome", args.chrome])
        if getattr(args, "jobs", None) and args.jobs > 1:
            cmd.extend(["--jobs", str(args.jobs)])
        if getattr(args, "repeat", None) and args.repeat > 1:
            cmd.extend(["--repeat", str(args.repeat)])
        r = sp.run(cmd, cwd=str(wt))
        return r.returncode
    finally:
        sp.run(["git", "worktree", "remove", "--force", str(wt)],
               cwd=str(HERE.parent.parent), capture_output=True)
        shutil.rmtree(wt, ignore_errors=True)


async def _run_parallel(files: list[Path], args, jobs: int) -> int:
    """Run step files *jobs* at a time, slowest first."""
    chrome = find_chrome(args.chrome)
    out = Path(args.out).resolve() if args.out else None
    if out:
        out.mkdir(parents=True, exist_ok=True)
    forms = ["phone"] if args.phone else ["desktop"] if args.desktop else ["desktop", "phone"]
    results: dict[str, tuple[int, int, float]] = {}  # file -> (pass, fail, seconds)

    async def _run_one(step_file: Path) -> None:
        steps = json.loads(step_file.read_text())
        cfg_dir = Path(tempfile.mkdtemp(prefix="kb-ui-cfg-"))
        password = secrets.token_urlsafe(18)
        make_config(cfg_dir, password)
        env = dict(
            os.environ,
            KB_HARNESS_CONFIG_DIR=str(cfg_dir),
            CLAUDE_CONFIG_DIR=str(cfg_dir / "claude"),
            KB_CLAUDE_MODEL_CATALOG=str(STEPS_DIR / "fixtures" / "claude_catalog.json"),
            KB_DISK_WARN_GB="1",
        )
        t0 = __import__("time").monotonic()
        fp = ft = 0
        log = open(cfg_dir / "server.log", "w")
        try:
            for form in forms:
                try:
                    (cfg_dir / "quota_state.json").unlink()
                except FileNotFoundError:
                    pass
                port = free_port()
                server = subprocess.Popen(
                    [sys.executable, "-m", "core.harness.server", "serve", "--host", "127.0.0.1", "--port", str(port)],
                    cwd=str(HERE.parent.parent), env=env, stdout=log, stderr=subprocess.STDOUT)
                try:
                    base = f"http://127.0.0.1:{port}"
                    wait_http(base + "/api/auth/status", 30)
                    p, f = await run_form(form, steps, base, password, chrome, out)
                    fp += p
                    ft += f
                finally:
                    server.terminate()
                    try:
                        server.wait(10)
                    except subprocess.TimeoutExpired:
                        server.kill()
        except Exception as exc:
            ft += 1
            print(f"  {step_file.name}: {exc}")
        finally:
            log.close()
            shutil.rmtree(cfg_dir, ignore_errors=True)
        elapsed = __import__("time").monotonic() - t0
        results[step_file.name] = (fp, ft, elapsed)

    sem = asyncio.Semaphore(jobs)

    async def _bounded(sf: Path) -> None:
        async with sem:
            await _run_one(sf)

    await asyncio.gather(*[_bounded(f) for f in files])
    total_p = total_f = 0
    for name, (p, f, secs) in sorted(results.items(), key=lambda kv: -kv[1][2]):
        total_p += p
        total_f += f
        status = "OK" if f == 0 else f"{f} FAIL"
        print(f"  {name:30s} {p:3d} passed  {status:>8s}  {secs:.1f}s")
    print(f"\n{total_p} passed, {total_f} failed")
    return 0 if total_f == 0 else 1


async def _run_repeat(args, repeat: int) -> int:
    """Run the same checks *repeat* times and report flaky ones."""
    runs: list[int] = []
    for i in range(1, repeat + 1):
        print(f"\n=== Run {i}/{repeat} ===")
        rc = await main_async(args)
        runs.append(rc)
    passes = sum(1 for r in runs if r == 0)
    print(f"\n=== Repeat summary: {passes}/{repeat} clean runs ===")
    if passes < repeat:
        print(f"Flaky: failed in {repeat - passes} of {repeat} runs.")
    return 0 if passes == repeat else 1


def main() -> None:
    ap = argparse.ArgumentParser(description="Automated UI checks for the KB harness (headless Chrome).")
    ap.add_argument("steps", nargs="?", default=None, help="JSON step file (default: every file in ui_checks/)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--phone", action="store_true", help="phone emulation only")
    g.add_argument("--desktop", action="store_true", help="desktop only")
    ap.add_argument("--out", help="directory for screenshots")
    ap.add_argument("--chrome", help="path to Chrome/Chromium")
    ap.add_argument("--jobs", type=int, default=1, help="run step files N at a time (each gets its own server)")
    ap.add_argument("--repeat", type=int, default=1, help="run N times and report flaky checks")
    ap.add_argument("--rev", default=None, help="git revision to test in a temporary worktree")
    args = ap.parse_args()
    if args.rev:
        sys.exit(asyncio.run(_run_with_rev(args.rev, args)))
    if args.repeat > 1:
        sys.exit(asyncio.run(_run_repeat(args, args.repeat)))
    if args.jobs > 1 and not args.steps:
        files = sorted(STEPS_DIR.glob("*.json"), key=lambda p: (p.name != "smoke.json", p.name))
        if len(files) > 1:
            sys.exit(asyncio.run(_run_parallel(files, args, args.jobs)))
    sys.exit(asyncio.run(main_async(args)))


if __name__ == "__main__":
    main()
