#!/usr/bin/env python3
"""Capture a secret from a signed-in browser session.

    .venv/bin/python -m core.harness.capture_secret \\
        --url "https://cloud.livekit.io/projects/*/settings/keys" \\
        --selector ".api-key-value" \\
        --key LIVEKIT_API_SECRET \\
        --file ~/.config/kb-harness/secrets.json

Opens a throwaway headed Chrome profile, navigates to the URL, waits for the user
to sign in (or for the selector to appear), reads the value, writes it to a mode-600
JSON file under the given key (merging with existing keys), and deletes the profile.
The value is never printed to stdout.
"""
import argparse
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))

from core.harness.ui_check import CDP, find_chrome, free_port  # noqa: E402


async def capture(url: str, selector: str, key: str, outfile: str, *,
                  chrome: str | None = None, timeout: int = 300) -> bool:
    """Open Chrome, wait for the value, write it, return True on success."""
    chrome_bin = find_chrome(chrome)
    profile = Path(tempfile.mkdtemp(prefix="kb-capture-"))
    port = free_port()
    proc = subprocess.Popen([
        chrome_bin,
        f"--remote-debugging-port={port}",
        f"--user-data-dir={profile}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-sync",
        url,
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        # Wait for DevTools to come up
        for _ in range(60):
            try:
                cdp = await CDP.connect(port)
                break
            except Exception:
                await asyncio.sleep(1)
        else:
            print("Could not connect to Chrome DevTools.", file=sys.stderr)
            return False

        print(f"Browser open at {url}")
        print(f"Sign in if needed. Waiting for element: {selector}")
        print(f"(timeout: {timeout}s)")

        # Poll for the selector to appear and have a non-empty value
        value = None
        for _ in range(timeout * 2):  # check every 0.5s
            try:
                result = await cdp.js(
                    f"(() => {{ const el = document.querySelector({json.dumps(selector)}); "
                    f"if (!el) return null; "
                    f"return el.value || el.textContent || el.innerText || null; }})()"
                )
                if result and str(result).strip():
                    value = str(result).strip()
                    break
            except Exception:
                pass
            await asyncio.sleep(0.5)

        if not value:
            print("Timed out waiting for the element to appear with a value.", file=sys.stderr)
            return False

        # Write to mode-600 JSON file, merging with existing keys
        out = Path(outfile).expanduser()
        out.parent.mkdir(parents=True, exist_ok=True)
        existing: dict = {}
        if out.exists():
            try:
                existing = json.loads(out.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                pass

        existing[key] = value
        fd = os.open(str(out), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.chmod(out, 0o600)  # the mode above is only for a new file
            os.write(fd, json.dumps(existing, indent=2).encode("utf-8"))
        finally:
            os.close(fd)

        print(f"✓ Saved {key} to {out} (mode 600, {len(value)} chars)")
        print("  (value not printed for security)")
        return True

    finally:
        proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
        shutil.rmtree(profile, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", required=True, help="URL to open (dashboard page with the secret)")
    ap.add_argument("--selector", required=True, help="CSS selector for the element containing the secret")
    ap.add_argument("--key", required=True, help="JSON key name to store the value under")
    ap.add_argument("--file", default="~/.config/kb-harness/secrets.json",
                    help="Path to the mode-600 JSON secrets file (default: %(default)s)")
    ap.add_argument("--chrome", help="Path to Chrome/Chromium binary")
    ap.add_argument("--timeout", type=int, default=300, help="Seconds to wait for sign-in + element (default: 300)")
    args = ap.parse_args()
    ok = asyncio.run(capture(args.url, args.selector, args.key, args.file,
                             chrome=args.chrome, timeout=args.timeout))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
