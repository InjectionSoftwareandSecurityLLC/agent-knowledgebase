#!/usr/bin/env python3
"""Project-agnostic web check driver: one command for any project's web UI.

    # Start a dev server and run checks:
    .venv/bin/python -m core.harness.web_check steps.json --serve "npm start" --port 3000

    # Check an already-running URL:
    .venv/bin/python -m core.harness.web_check steps.json --url http://localhost:8080

    # Phone emulation:
    .venv/bin/python -m core.harness.web_check steps.json --url http://localhost:8080 --phone

    # Multiple screen sizes:
    .venv/bin/python -m core.harness.web_check steps.json --url http://localhost:8080 --sizes "390x844,1920x1080"

Step file format (JSON array of steps):

    [
      {"navigate": "/"},
      {"wait": "document.readyState === 'complete'", "timeout": 10},
      {"eval": "document.title.includes('My App')", "name": "page title"},
      {"click": "#login-button"},
      {"type": {"selector": "#username", "text": "admin"}},
      {"screenshot": "homepage.png"},
      {"eval": "!document.querySelector('.error')", "name": "no errors"},
      {"dialog": "accept"},
      {"sleep": 1}
    ]

Step types:
  navigate  — go to a path (relative to base URL) or full URL, and wait until it has loaded
  wait      — poll an expression until truthy (timeout in seconds, default 10)
  eval      — evaluate JS and check the result is truthy
  click     — click an element by CSS selector
  type      — type text into an element {selector, text}
  file      — set files on an input {selector, paths: [...]}
  submit    — submit a form by selector
  screenshot — save a PNG in the --out folder (the size is added to its name when there are several)
  dialog    — answer alert/confirm boxes from here on with "accept" or "dismiss" (the default)
  sleep     — wait N seconds
  name      — optional label for any step (shown in output)
"""
import argparse
import asyncio
import base64
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))

from core.harness.ui_check import CDP, CHROME_NO_CLONE_FLAG, find_chrome, free_port, wait_http  # noqa: E402

# Common screen sizes for responsive testing
PHONE_SIZE = (390, 844)     # iPhone 14
TABLET_SIZE = (820, 1180)   # iPad Air
DESKTOP_SIZE = (1920, 1080)

PHONE_UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")


def _parse_size(s: str) -> tuple[int, int]:
    w, _, h = s.partition("x")
    return int(w), int(h)


async def navigate(cdp: CDP, url: str) -> None:
    cdp.loaded.clear()
    res = await cdp.send("Page.navigate", url=url)
    if res.get("errorText"):
        raise RuntimeError(f"{url}: {res['errorText']}")
    if res.get("loaderId"):  # none when only the #fragment changed: nothing loads then
        await asyncio.wait_for(cdp.loaded.wait(), 30)


async def run_steps(cdp: CDP, steps: list[dict], base_url: str, *,
                    out_dir: Path | None = None, label: str = "", suffix: str = "") -> tuple[int, int]:
    """Run a list of steps against an open CDP session. Returns (passed, failed)."""
    passed = failed = 0

    for i, step in enumerate(steps):
        name = step.get("name", "")
        n = i + 1
        prefix = f"  {label}{n:>3}" if label else f"  {n:>3}"

        try:
            if "navigate" in step:
                path = step["navigate"]
                url = path if path.startswith("http") else base_url.rstrip("/") + "/" + path.lstrip("/")
                await navigate(cdp, url)
                passed += 1
                print(f"{prefix} PASS navigate {path}")

            elif "wait" in step:
                expr = step["wait"]
                timeout = step.get("timeout", 10)
                deadline = time.monotonic() + timeout
                result = None
                while time.monotonic() < deadline:
                    result = await cdp.js(f"Boolean({expr})")
                    if result:
                        break
                    await asyncio.sleep(0.3)
                if result:
                    passed += 1
                    print(f"{prefix} PASS {name or 'wait'}")
                else:
                    failed += 1
                    print(f"{prefix} FAIL {name or 'wait'}: timed out after {timeout}s")

            elif "eval" in step:
                result = await cdp.js(step["eval"])
                if result:
                    passed += 1
                    detail = f" = {result}" if not isinstance(result, bool) else ""
                    print(f"{prefix} PASS {name or 'eval'}{detail}")
                else:
                    failed += 1
                    print(f"{prefix} FAIL {name or 'eval'}: got {result!r}")

            elif "click" in step:
                sel = step["click"]
                result = await cdp.js(
                    f"(() => {{ const el = document.querySelector({json.dumps(sel)}); "
                    f"if (!el) return 'not found'; el.click(); return 'clicked'; }})()"
                )
                if result == "clicked":
                    passed += 1
                    print(f"{prefix} PASS click {sel}")
                else:
                    failed += 1
                    print(f"{prefix} FAIL click {sel}: {result}")

            elif "type" in step:
                data = step["type"]
                sel = data["selector"]
                text = data["text"]
                result = await cdp.js(
                    f"(() => {{ const el = document.querySelector({json.dumps(sel)}); "
                    f"if (!el) return 'not found'; el.focus(); el.value = {json.dumps(text)}; "
                    f"el.dispatchEvent(new Event('input', {{bubbles:true}})); return 'typed'; }})()"
                )
                if result == "typed":
                    passed += 1
                    print(f"{prefix} PASS type into {sel}")
                else:
                    failed += 1
                    print(f"{prefix} FAIL type into {sel}: {result}")

            elif "submit" in step:
                sel = step["submit"]
                result = await cdp.js(
                    f"(() => {{ const el = document.querySelector({json.dumps(sel)}); "
                    f"if (!el) return 'not found'; el.submit(); return 'submitted'; }})()"
                )
                passed += 1 if result == "submitted" else 0
                failed += 0 if result == "submitted" else 1
                print(f"{prefix} {'PASS' if result == 'submitted' else 'FAIL'} submit {sel}")

            elif "screenshot" in step:
                if out_dir:
                    shot = Path(step["screenshot"]).name
                    target = out_dir / f"{Path(shot).stem}{suffix}.png"
                    target.write_bytes(base64.b64decode((await cdp.send("Page.captureScreenshot", format="png"))["data"]))
                    print(f"{prefix} PASS screenshot {target}")
                    passed += 1
                else:
                    print(f"{prefix} SKIP screenshot (no --out dir)")
                    passed += 1

            elif "dialog" in step:
                if step["dialog"] not in ("accept", "dismiss"):
                    raise ValueError('use "accept" or "dismiss"')
                cdp.dialog = step["dialog"] == "accept"
                passed += 1
                print(f"{prefix} PASS dialog auto-{step['dialog']}")

            elif "file" in step:
                data = step["file"]
                paths = [str(Path(p).expanduser().resolve()) for p in data["paths"]]
                missing = [p for p in paths if not Path(p).is_file()]
                if missing:
                    raise FileNotFoundError(", ".join(missing))
                found = await cdp.send("Runtime.evaluate", expression=f"document.querySelector({json.dumps(data['selector'])})")
                if "objectId" not in found["result"]:
                    raise RuntimeError(f"{data['selector']} not found")
                await cdp.send("DOM.setFileInputFiles", files=paths, objectId=found["result"]["objectId"])
                passed += 1
                print(f"{prefix} PASS file into {data['selector']}")

            elif "sleep" in step:
                await asyncio.sleep(float(step["sleep"]))
                passed += 1
                print(f"{prefix} PASS sleep {step['sleep']}s")

            else:
                failed += 1
                print(f"{prefix} FAIL unknown step type: {list(step.keys())}")

        except Exception as exc:
            failed += 1
            print(f"{prefix} FAIL {name or list(step.keys())[0]}: {exc}")

    # Check for console errors
    errors = [e for e in cdp.errors if "favicon" not in e.lower()]
    if errors:
        for e in errors[:5]:
            print(f"  PAGE ERROR {e[:200]}")
        failed += len(errors)

    return passed, failed


async def main_async(args) -> int:
    chrome = find_chrome(args.chrome)
    steps = json.loads(Path(args.steps).read_text())
    out = Path(args.out).resolve() if args.out else None
    if out:
        out.mkdir(parents=True, exist_ok=True)

    # Parse sizes
    if args.sizes:
        sizes = [_parse_size(s.strip()) for s in args.sizes.split(",")]
    elif args.phone:
        sizes = [PHONE_SIZE]
    else:
        sizes = [DESKTOP_SIZE]

    # Start dev server if requested
    server_proc = None
    base_url = args.url
    if args.serve:
        port = args.port or free_port()
        base_url = f"http://127.0.0.1:{port}"
        env = dict(os.environ, PORT=str(port))
        server_proc = subprocess.Popen(
            args.serve, shell=True, env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            preexec_fn=os.setsid if hasattr(os, "setsid") else None,
        )
        try:
            wait_http(base_url, timeout=30)
        except Exception:
            print(f"Dev server didn't start at {base_url} within 30s", file=sys.stderr)
            if server_proc:
                os.killpg(os.getpgid(server_proc.pid), signal.SIGTERM)
            return 1

    total_p = total_f = 0
    profile = Path(tempfile.mkdtemp(prefix="kb-webcheck-"))

    try:
        for width, height in sizes:
            size_label = f"{width}x{height}"
            is_phone = width < 500
            ua = PHONE_UA if is_phone else ""

            port = free_port()
            chrome_args = [
                chrome,
                f"--remote-debugging-port={port}",
                f"--user-data-dir={profile}",
                "--headless=new",
                "--no-first-run",
                "--disable-sync",
                "--disable-gpu",
                "--no-default-browser-check",
                CHROME_NO_CLONE_FLAG,
                f"--window-size={width},{height}",
            ]
            if ua:
                chrome_args.append(f"--user-agent={ua}")

            proc = subprocess.Popen(chrome_args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                await asyncio.to_thread(wait_http, f"http://127.0.0.1:{port}/json/version", 20)
                cdp = await CDP.connect(port)
                cdp.dialog = False
                await cdp.send("Emulation.setDeviceMetricsOverride", width=width, height=height,
                               deviceScaleFactor=3 if is_phone else 1, mobile=is_phone)
                if is_phone:
                    await cdp.send("Emulation.setTouchEmulationEnabled", enabled=True, maxTouchPoints=5)

                print(f"\n{'=' * 40}")
                print(f"  {size_label} {'(phone)' if is_phone else '(desktop)'}")
                print(f"{'=' * 40}")

                # Navigate to base URL first
                await navigate(cdp, base_url)

                p, f = await run_steps(cdp, steps, base_url, out_dir=out, label=f"[{size_label}] ",
                                       suffix=f"_{size_label}" if len(sizes) > 1 else "")
                total_p += p
                total_f += f
                await cdp.close()
            finally:
                proc.terminate()
                try:
                    proc.wait(10)
                except subprocess.TimeoutExpired:
                    proc.kill()
    finally:
        shutil.rmtree(profile, ignore_errors=True)
        if server_proc:
            try:
                os.killpg(os.getpgid(server_proc.pid), signal.SIGTERM)
            except (ProcessLookupError, OSError):
                server_proc.terminate()
            try:
                server_proc.wait(10)
            except subprocess.TimeoutExpired:
                server_proc.kill()

    print(f"\n{total_p} passed, {total_f} failed")
    return 0 if total_f == 0 else 1


def main():
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("steps", help="JSON step file")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--url", help="Base URL of an already-running server")
    g.add_argument("--serve", help="Shell command to start a dev server (killed after checks)")
    ap.add_argument("--port", type=int, help="Port for the dev server (with --serve; default: auto)")
    ap.add_argument("--phone", action="store_true", help="Run at phone size (390x844)")
    ap.add_argument("--sizes", help="Comma-separated WxH sizes to test (e.g. '390x844,1920x1080')")
    ap.add_argument("--out", help="Directory for screenshots")
    ap.add_argument("--chrome", help="Path to Chrome/Chromium")
    sys.exit(asyncio.run(main_async(ap.parse_args())))


if __name__ == "__main__":
    main()
