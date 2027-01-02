"""`web_check` and `capture_secret` in a real, headless Chrome, on a small page served from a temporary folder."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from core.harness.ui_check import CHROME_NO_CLONE_FLAG, find_chrome, free_port

KB = Path(__file__).resolve().parents[2]


def _working_chrome() -> str | None:
    """Chrome, if there is one and it starts: in most containers its sandbox can't."""
    try:
        chrome = find_chrome(None)
        r = subprocess.run([chrome, "--headless=new", CHROME_NO_CLONE_FLAG, "--dump-dom", "data:text/html,<p>up</p>"],
                           capture_output=True, text=True, timeout=60)
    except (SystemExit, OSError, subprocess.TimeoutExpired):
        return None
    return chrome if "<p>up</p>" in r.stdout else None


CHROME = None if sys.platform == "win32" else _working_chrome()
pytestmark = pytest.mark.skipif(not CHROME, reason="needs a Chrome or Chromium that starts")

PAGE = """<!doctype html><title>Shop</title><meta name="viewport" content="width=device-width"><link rel="icon" href="data:,">
<input id="name" oninput="document.title = this.value"><input id="up" type="file">
<button id="ask" onclick="window.answer = confirm('Sure?')">Ask</button><p id="key">s3cret-value</p>"""


@pytest.fixture
def site(tmp_path):
    folder = tmp_path / "site"
    folder.mkdir()
    (folder / "index.html").write_text(PAGE)
    (folder / "two.html").write_text(PAGE.replace("Shop", "Page two"))
    return folder


def run(tmp_path, site, steps, *args):
    (tmp_path / "steps.json").write_text(json.dumps(steps))
    port = str(free_port())
    return subprocess.run([sys.executable, "-m", "core.harness.web_check", str(tmp_path / "steps.json"), "--serve",
                           f"exec {sys.executable} -m http.server {port} --bind 127.0.0.1 -d {site}", "--port", port, *args],
                          cwd=KB, capture_output=True, text=True, timeout=120)


def test_every_kind_of_step_does_what_it_says(tmp_path, site):
    (tmp_path / "photo.txt").write_text("x")
    r = run(tmp_path, site, [
        {"navigate": "/two.html"}, {"eval": "document.title === 'Page two'"}, {"navigate": "/two.html#end"}, {"navigate": "/"},
        {"wait": "document.readyState === 'complete'"}, {"type": {"selector": "#name", "text": "Ada"}}, {"eval": "document.title === 'Ada'"},
        {"click": "#ask"}, {"eval": "window.answer === false"}, {"dialog": "accept"}, {"click": "#ask"}, {"eval": "window.answer === true"},
        {"file": {"selector": "#up", "paths": [str(tmp_path / "photo.txt")]}}, {"eval": "document.querySelector('#up').files[0].name === 'photo.txt'"},
        {"eval": "innerWidth < 500 || innerWidth === 1000"}, {"screenshot": "home.png"}],
        "--sizes", "390x844,1000x700", "--out", str(tmp_path / "shots"))
    assert r.returncode == 0, r.stdout + r.stderr
    for name in ("home_390x844.png", "home_1000x700.png"):
        assert (tmp_path / "shots" / name).read_bytes().startswith(b"\x89PNG")


def test_what_is_wrong_fails(tmp_path, site):
    r = run(tmp_path, site, [{"eval": "document.title === 'Nope'"}, {"click": "#gone"}, {"clikc": "#ask"}, {"eval": "console.error('broken') || true"}])
    assert r.returncode == 1 and "1 passed, 4 failed" in r.stdout, r.stdout + r.stderr


def test_a_secret_is_saved_and_never_shown(tmp_path, site):
    chrome = tmp_path / "chrome"  # the real one shows its window, for the user to sign in
    chrome.write_text(f'#!/bin/sh\nexec "{CHROME}" --headless=new "$@"\n')
    chrome.chmod(0o755)
    out = tmp_path / "secrets.json"
    out.write_text('{"OTHER": "stays"}')
    out.chmod(0o644)
    r = subprocess.run([sys.executable, "-m", "core.harness.capture_secret", "--url", (site / "index.html").as_uri(), "--selector", "#key",
                        "--key", "API_KEY", "--file", str(out), "--chrome", str(chrome), "--timeout", "20"],
                       cwd=KB, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert json.loads(out.read_text()) == {"OTHER": "stays", "API_KEY": "s3cret-value"}
    assert os.stat(out).st_mode & 0o777 == 0o600
    assert "s3cret" not in r.stdout + r.stderr
