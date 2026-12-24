"""The harness as a sign-in service, tried from the attacker's side."""
from __future__ import annotations

import base64
import hashlib
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from urllib.parse import parse_qs, unquote, urlsplit

import jwt
from fastapi import FastAPI
from fastapi.testclient import TestClient

from core.harness import oidc_provider
from core.harness.auth import COOKIE_NAME, PAGE_KEY_HEADER, issue_session_token, session_key, verify_session_token

HERE = "http://127.0.0.1:8787"
BACK = "http://127.0.0.1:8790/auth/callback"
VERIFIER = "v" * 64
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).rstrip(b"=").decode()


class OidcProviderTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.auth = {"initialized": True, "session_secret": "k" * 64, "token_version": 1, "session_ttl_days": 30}
        self.cfg = SimpleNamespace(config_dir=Path(folder.name), data={"auth": self.auth})
        app = FastAPI()
        self.store = oidc_provider.register(app, self.cfg)
        self.app = app
        self.secret, self.subject = self.store.connect("factory", "Factory", [BACK], HERE)
        self.b = self.browser(signed_in=True)

    def browser(self, signed_in: bool) -> TestClient:
        if not signed_in:
            return TestClient(self.app, base_url=HERE, follow_redirects=False)
        cookie = issue_session_token(self.auth)[0]
        key = session_key(verify_session_token(cookie, self.auth), self.auth, "page")
        return TestClient(self.app, base_url=HERE, cookies={COOKIE_NAME: cookie}, headers={PAGE_KEY_HEADER: key}, follow_redirects=False)

    def ask(self, b: TestClient, url: str, **kw):
        """What a browser does: follow the link, then let the page it gets ask again with its key."""
        r = b.get(url, **kw)
        if r.status_code != 200:
            return r
        self.assertIn("oidc_authorize.js", r.text)
        r = b.post(url, **kw)
        return SimpleNamespace(status_code=303, headers={"location": r.json()["go"]}, text=r.text)

    def authorize(self, b: TestClient | None = None, **change: str | None):
        q = {"client_id": "factory", "redirect_uri": BACK, "response_type": "code", "scope": "openid", "state": "st", "nonce": "no",
             "code_challenge": CHALLENGE, "code_challenge_method": "S256", **change}
        return self.ask(b or self.b, "/oidc/authorize", params={k: v for k, v in q.items() if v is not None})

    def answer(self, r) -> dict[str, str]:
        self.assertEqual(r.status_code, 303, r.text)
        self.assertTrue(r.headers["location"].startswith(BACK + "?"), r.headers["location"])
        return {k: v[0] for k, v in parse_qs(urlsplit(r.headers["location"]).query).items()}

    def token(self, code: str, auth: tuple[str, str] | None = None, **change: str | None):
        form = {"grant_type": "authorization_code", "code": code, "redirect_uri": BACK, "code_verifier": VERIFIER, **change}
        return TestClient(self.app, base_url=HERE).post(
            "/oidc/token", data={k: v for k, v in form.items() if v is not None}, auth=auth or ("factory", self.secret))

    def refused(self, r, error: str) -> None:
        self.assertGreaterEqual(r.status_code, 400)
        self.assertEqual(r.json()["error"], error)
        self.assertNotIn("id_token", r.json())

    def test_the_whole_way(self) -> None:
        meta = self.b.get("/.well-known/openid-configuration").json()
        self.assertEqual((meta["issuer"], meta["authorization_endpoint"]), (HERE, f"{HERE}/oidc/authorize"))
        back = self.answer(self.authorize())
        self.assertEqual((back["state"], back["iss"]), ("st", HERE))
        r = self.token(back["code"])
        self.assertEqual(r.headers["cache-control"], "no-store")
        token = r.json()["id_token"]
        key = jwt.PyJWKSet.from_dict(self.b.get("/oidc/jwks").json())[jwt.get_unverified_header(token)["kid"]]
        claims = jwt.decode(token, key, algorithms=["RS256"], audience="factory", issuer=HERE)
        self.assertEqual((claims["sub"], claims["nonce"]), (self.subject, "no"))
        # Nothing about the maintainer but a random id.
        self.assertEqual(set(claims), {"iss", "sub", "aud", "iat", "exp", "auth_time", "nonce"})
        form = {"client_id": "factory", "client_secret": self.secret}
        self.assertEqual(self.token(self.answer(self.authorize())["code"], auth=("", ""), **form).status_code, 401)
        r = TestClient(self.app, base_url=HERE).post("/oidc/token", data={
            "grant_type": "authorization_code", "code": self.answer(self.authorize())["code"], "redirect_uri": BACK, "code_verifier": VERIFIER, **form})
        self.assertEqual(r.status_code, 200)

    def test_the_browser_is_only_ever_sent_to_a_registered_address(self) -> None:
        for uri in ("https://evil.example/", BACK + "/", BACK + "?x=1", BACK + "#x", BACK.upper(), "http://127.0.0.1:8790/", "http://127.0.0.1:8790@evil.example/auth/callback", "", None):
            for b in (self.b, self.browser(signed_in=False)):
                r = self.authorize(b, redirect_uri=uri)
                self.assertEqual(r.status_code, 400, uri)
                self.assertNotIn("location", r.headers)
        self.assertEqual(self.authorize(client_id="someone").status_code, 400)
        two = self.ask(self.b, f"/oidc/authorize?client_id=factory&redirect_uri=https://evil.example&redirect_uri={BACK}&response_type=code&scope=openid"
                         f"&code_challenge={CHALLENGE}&code_challenge_method=S256")
        self.assertEqual(self.answer(two)["error"], "invalid_request")

    def test_weak_requests_get_no_code(self) -> None:
        for change, error in (
            ({"response_type": "token"}, "unsupported_response_type"), ({"response_type": "id_token"}, "unsupported_response_type"),
            ({"scope": "profile"}, "invalid_scope"), ({"code_challenge": None}, "invalid_request"),
            ({"code_challenge_method": "plain"}, "invalid_request"), ({"code_challenge_method": None}, "invalid_request"),
            ({"code_challenge": CHALLENGE + "\n"}, "invalid_request"), ({"code_challenge": "short"}, "invalid_request"),
        ):
            back = self.answer(self.authorize(**change))
            self.assertEqual(back["error"], error, change)
            self.assertNotIn("code", back)

    def test_without_a_harness_session_there_is_no_code(self) -> None:
        b = self.browser(signed_in=False)
        self.assertEqual(self.answer(self.authorize(b, prompt="none"))["error"], "login_required")
        r = self.authorize(b)
        path, _, query = r.headers["location"].partition("?continue=")
        self.assertEqual(path, "/")
        again = unquote(query)
        self.assertTrue(again.startswith("/oidc/authorize?"))
        self.assertIn("code", self.answer(self.ask(self.b, again)))  # the same request, once signed in
        b.cookies.set(COOKIE_NAME, issue_session_token({**self.auth, "session_secret": "x" * 64})[0])
        self.assertEqual(self.answer(self.authorize(b, prompt="none"))["error"], "login_required")
        self.auth["initialized"] = False
        self.assertEqual(self.answer(self.authorize(prompt="none"))["error"], "login_required")

    def test_the_cookie_alone_gets_no_code(self) -> None:
        # What another web server on the same host name receives when the browser opens it.
        thief = self.browser(signed_in=True)
        good = thief.headers.pop(PAGE_KEY_HEADER)
        for key in (None, "", "x", good[:-1], good + "=", "é"):
            headers = {} if key is None else {PAGE_KEY_HEADER: key.encode("latin-1")}
            back = self.answer(self.authorize(thief, prompt="none") if key is None else self.ask(thief, "/oidc/authorize", headers=headers, params={
                "client_id": "factory", "redirect_uri": BACK, "response_type": "code", "scope": "openid", "prompt": "none",
                "code_challenge": CHALLENGE, "code_challenge_method": "S256"}))
            self.assertEqual(back["error"], "login_required", key)

    def test_a_code_works_once_for_the_app_and_request_it_was_made_for(self) -> None:
        other_secret, _ = self.store.connect("other", "Other", ["http://127.0.0.1:9000/cb"], HERE)
        def code() -> str:
            return self.answer(self.authorize())["code"]

        used = code()
        self.assertEqual(self.token(used).status_code, 200)
        self.refused(self.token(used), "invalid_grant")
        self.refused(self.token(code(), auth=("other", other_secret)), "invalid_grant")
        for change in ({"code_verifier": "w" * 64}, {"code_verifier": None}, {"code_verifier": ""}, {"redirect_uri": BACK + "/"}, {"redirect_uri": None}, {"code": "nope"}, {"code": None}):
            self.refused(self.token(**{"code": code(), **change}), "invalid_grant")
        # A wrong try uses the code up, so it can't be guessed at.
        burnt = code()
        self.refused(self.token(burnt, code_verifier="w" * 64), "invalid_grant")
        self.refused(self.token(burnt), "invalid_grant")
        self.refused(self.token(code(), grant_type="password"), "unsupported_grant_type")

    def test_codes_run_out_and_die_with_sign_out_everywhere(self) -> None:
        code = self.answer(self.authorize())["code"]
        later = time.monotonic() + oidc_provider.CODE_SECONDS + 1
        with mock.patch.object(oidc_provider.time, "monotonic", return_value=later):
            self.refused(self.token(code), "invalid_grant")
        code = self.answer(self.authorize())["code"]
        self.auth["token_version"] = 2
        self.refused(self.token(code), "invalid_grant")

    def test_only_the_app_itself_can_use_its_codes(self) -> None:
        for auth in (("factory", "wrong"), ("factory", ""), ("", ""), ("nobody", ""), ("nobody", self.secret)):
            self.refused(self.token(self.answer(self.authorize())["code"], auth=auth), "invalid_client")
        self.store.disconnect("factory")
        self.refused(self.token("x"), "invalid_client")
        self.assertEqual(self.authorize().status_code, 400)

    def test_secrets_are_stored_hashed_and_privately(self) -> None:
        text = self.store.path.read_text()
        self.assertNotIn(self.secret, text)
        self.assertEqual(self.store.path.stat().st_mode & 0o077, 0)
        new, subject = self.store.connect("factory", "Factory", [BACK], HERE)
        self.assertEqual(subject, self.subject)
        self.refused(self.token(self.answer(self.authorize())["code"]), "invalid_client")  # the old secret
        self.assertEqual(self.token(self.answer(self.authorize())["code"], auth=("factory", new)).status_code, 200)

    def test_nothing_is_there_until_an_app_is_connected(self) -> None:
        self.store.path.unlink()
        for path in ("/.well-known/openid-configuration", "/oidc/jwks"):
            self.assertEqual(self.b.get(path).status_code, 404)
        self.assertEqual(self.authorize().status_code, 400)
        self.assertEqual(self.token("x").status_code, 404)

    def test_any_app_can_be_connected_but_not_to_a_careless_address(self) -> None:
        shop = "https://shop.example/cb"
        done = oidc_provider.connect_app(self.store, "shop", "", [shop], HERE + "/")
        self.assertEqual((done["issuer"], done["your_id"]), (HERE, self.subject))
        self.assertEqual(self.store.load()["clients"]["shop"]["redirect_uris"], [shop])
        self.assertNotIn(done["client_secret"], self.store.path.read_text())
        for back in ("http://shop.example/cb", "https://shop.example", "https://shop.example/cb?x=1", "https://a@shop.example/cb", "javascript:alert(1)", ""):
            with self.assertRaises(ValueError, msg=back):
                oidc_provider.connect_app(self.store, "shop", "", [back], HERE)
        for client_id, address in (("a b", HERE), ("-x", HERE), ("shop", "https://elsewhere.example")):
            with self.assertRaises(ValueError, msg=client_id):
                oidc_provider.connect_app(self.store, client_id, "", [shop], address)
        self.assertEqual(self.token("x", auth=("factory", self.secret)).json()["error"], "invalid_grant")  # still connected


if __name__ == "__main__":
    unittest.main()
