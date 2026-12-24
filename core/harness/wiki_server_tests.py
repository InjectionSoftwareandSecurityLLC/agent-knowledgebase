"""Unit and integration tests for core.harness.wiki_server.

Runs fast with a stub kbsite.py in a temporary directory so no real site build
is touched. Verifies unified authenticated `/wiki-site/` serving across all hosts.
"""
from __future__ import annotations

import asyncio
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from core.harness.auth import COOKIE_NAME, PAGE_KEY_HEADER, issue_session_token, require_auth, session_key, verify_session_token
from core.harness.wiki_server import WikiServerManager, register


FAKE_KBSITE = """\
import pathlib, sys

cmd = sys.argv[1]
out = pathlib.Path(sys.argv[sys.argv.index("--out") + 1])
if cmd == "build":
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text("<h1>KB Test</h1>", encoding="utf-8")
    print(f"built 42 pages into {out}: 42 written, 0 removed")
    sys.exit(0)
"""


class _FakeCfg:
    def __init__(self) -> None:
        self.data: dict = {"auth": {"initialized": True, "session_secret": "k" * 64, "token_version": 1}}
        self.saved = 0

    def save(self) -> None:
        self.saved += 1


class WikiServerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="kb-wiki-srv-test-")
        self.root = Path(self.tmp.name)
        self.stub = self.root / "kbsite.py"
        self.stub.write_text(FAKE_KBSITE, encoding="utf-8")
        self.cfg = _FakeCfg()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_build_start_stop_lifecycle(self) -> None:
        async def _run():
            self.cfg.data["jobs"] = {"wiki_server": {"autostart": False}}
            mgr = WikiServerManager(self.cfg, kb_root=self.root, python_bin=sys.executable, kbsite_script=self.stub)
            st0 = mgr.status()
            self.assertFalse(st0["running"])
            self.assertFalse(st0["site_exists"])
            self.assertEqual(st0["local_url"], "/wiki-site/")
            self.assertIsNone(st0["lan_url"])

            # Start when _site/ doesn't exist yet -> triggers build then enables serving.
            st1 = await mgr.start(rebuild=False)
            self.assertTrue(st1["building"])
            for _ in range(40):
                st = mgr.status()
                if st["running"] and not st["building"]:
                    break
                await asyncio.sleep(0.05)
            st2 = mgr.status()
            self.assertTrue(st2["running"], st2)
            self.assertTrue(st2["managed"])
            self.assertFalse(st2["external"])
            self.assertTrue(st2["site_exists"])
            self.assertIn("built 42 pages", st2["last_build_summary"])

            # Stop disables serving cleanly.
            st3 = await mgr.stop()
            self.assertFalse(st3["running"])
            self.assertFalse(st3["managed"])

        asyncio.run(_run())

    def test_routes_enforce_auth_and_gate_wiki_site(self) -> None:
        app = FastAPI()
        auth_calls = []

        def fake_auth(request, auth_cfg, check_csrf=False):
            auth_calls.append((request.url.path, check_csrf))

        self.cfg.data["jobs"] = {"wiki_server": {"autostart": False}}
        mgr = register(app, self.cfg, fake_auth)
        mgr.kb_root = self.root
        mgr.site_dir = self.root / "_site"
        mgr.kbsite_script = self.stub
        mgr.python_bin = sys.executable

        (self.root / "_site").mkdir(parents=True, exist_ok=True)
        (self.root / "_site" / "index.html").write_text("<h1>KB// Wiki</h1>", encoding="utf-8")

        auth = self.cfg.data["auth"]
        cookie = issue_session_token(auth)[0]
        self.private = f"/wiki-site/~{session_key(verify_session_token(cookie, auth), auth, 'wiki')}/"
        client = TestClient(app, cookies={COOKIE_NAME: cookie})

        # Stopped -> /wiki-site/ returns 503.
        r0 = client.get(self.private)
        self.assertEqual(r0.status_code, 503)

        # Start -> /wiki-site/ returns 200 with built HTML.
        rs = client.post("/api/system/wiki/start", json={"rebuild": False})
        self.assertEqual(rs.status_code, 200)
        self.assertTrue(rs.json()["running"])
        r1 = client.get(self.private)
        self.assertEqual(r1.status_code, 200)
        self.assertIn("KB// Wiki", r1.text)

        # Stop -> /wiki-site/ returns 503 again.
        client.post("/api/system/wiki/stop")
        self.assertEqual(client.get(self.private).status_code, 503)

        # Config validation + CSRF check.
        bad = client.post("/api/system/wiki/config", json={"port": 80})
        self.assertEqual(bad.status_code, 400)
        ok = client.post("/api/system/wiki/config", json={"autostart": True})
        self.assertEqual(ok.status_code, 200)
        self.assertTrue(ok.json()["autostart"])
        post_checks = [csrf for path, csrf in auth_calls if path.endswith("/config")]
        self.assertTrue(all(post_checks))

    def test_the_cookie_alone_reads_no_page(self) -> None:
        app = FastAPI()
        auth = self.cfg.data["auth"]
        mgr = register(app, self.cfg, require_auth)
        mgr.site_dir = self.root / "_site"
        mgr.site_dir.mkdir()
        (mgr.site_dir / "a.html").write_text("private words", encoding="utf-8")
        mgr.status = lambda: {"running": True}
        (mgr.site_dir / "index.html").write_text("private words", encoding="utf-8")
        cookie = issue_session_token(auth)[0]
        session = verify_session_token(cookie, auth)
        signed_in = {"cookies": {COOKIE_NAME: cookie}, "follow_redirects": False}
        thief = TestClient(app, **signed_in)
        self.assertEqual(thief.get("/api/system/wiki/address").status_code, 401)
        for path in ("/wiki-site/", "/wiki-site/a.html", "/wiki-site/~/a.html", "/wiki-site/~x/a.html", f"/wiki-site/~{session_key(session, auth, 'page')}/a.html"):
            self.assertNotIn("private words", thief.get(path).text, path)
        owner = TestClient(app, headers={PAGE_KEY_HEADER: session_key(session, auth, "page")}, **signed_in)
        address = owner.get("/api/system/wiki/address").json()["address"]
        self.assertIn("private words", owner.get(address + "a.html").text)
        self.assertNotIn("private words", TestClient(app).get(address + "a.html").text)  # nor the address alone


if __name__ == "__main__":
    unittest.main()
