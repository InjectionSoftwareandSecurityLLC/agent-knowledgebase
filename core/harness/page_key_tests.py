"""Being signed in takes the cookie and the page's key. Tried as another web server that was sent the cookie."""
from __future__ import annotations

import unittest

from fastapi import FastAPI, Request, Response, WebSocket
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from core.harness.auth import (
    CSRF_HEADER, PAGE_KEY_HEADER, WS_KEY_PREFIX, WS_PROTOCOL, clear_session_cookie, issue_session_token,
    require_auth, session_of, set_session_cookie, verify_ws_auth_and_origin,
)

HERE = "http://127.0.0.1:8787"


class PageKeyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.auth = auth = {"initialized": True, "session_secret": "k" * 64, "token_version": 1, "session_ttl_days": 30}
        app = FastAPI()

        @app.post("/login")
        def login(request: Request, response: Response):
            token, csrf = issue_session_token(auth)
            set_session_cookie(response, token, request, auth)
            return {"csrf": csrf}

        @app.post("/logout")
        def logout(response: Response):
            clear_session_cookie(response)

        @app.get("/status")
        def status(request: Request):
            session = session_of(request, auth)
            return {"in": bool(session), "csrf": session and session["csrf"]}

        @app.api_route("/thing", methods=["GET", "POST"])
        def thing(request: Request):
            require_auth(request, auth, check_csrf=True)
            return "ok"

        @app.websocket("/ws")
        async def ws(websocket: WebSocket):
            if not verify_ws_auth_and_origin(websocket, auth):
                await websocket.close(code=4401)
                return
            await websocket.accept(subprotocol=WS_PROTOCOL)
            await websocket.send_text("hello")

        self.b = TestClient(app, base_url=HERE)
        answer = self.b.post("/login")
        self.csrf, self.key = answer.json()["csrf"], answer.headers[PAGE_KEY_HEADER]

    def listen(self, *protocols: str) -> str:
        with self.b.websocket_connect(HERE.replace("http", "ws") + "/ws", subprotocols=list(protocols) or None, headers={"origin": HERE}) as ws:
            self.assertEqual(ws.accepted_subprotocol, "kb")
            return ws.receive_text()

    def test_cookie_and_key_together_open_everything(self) -> None:
        self.assertEqual(self.b.get("/thing", headers={PAGE_KEY_HEADER: self.key}).status_code, 200)
        self.assertEqual(self.b.post("/thing", headers={PAGE_KEY_HEADER: self.key, CSRF_HEADER: self.csrf}).status_code, 200)
        self.assertEqual(self.b.get("/status", headers={PAGE_KEY_HEADER: self.key}).json(), {"in": True, "csrf": self.csrf})
        self.assertEqual(self.listen("kb", WS_KEY_PREFIX + self.key), "hello")

    def test_the_cookie_alone_opens_nothing(self) -> None:
        other = self.b.post("/login").headers[PAGE_KEY_HEADER]  # another session's key; the jar now has that session
        self.assertNotEqual(other, self.key)
        for key in ("", "x", self.key, other[:-1], other + "=", self.csrf):
            head = {PAGE_KEY_HEADER: key, CSRF_HEADER: self.csrf}
            self.assertEqual(self.b.get("/thing", headers=head).status_code, 401, key)
            self.assertEqual(self.b.post("/thing", headers=head).status_code, 401, key)
            self.assertEqual(self.b.get("/status", headers=head).json(), {"in": False, "csrf": None})
            with self.assertRaises(WebSocketDisconnect):
                self.listen("kb", WS_KEY_PREFIX + key)
        for protocols in ((), ("kb",), (other,)):
            with self.assertRaises(WebSocketDisconnect):
                self.listen(*protocols)

    def test_the_key_isnt_in_the_cookie_and_opens_nothing_alone(self) -> None:
        self.assertNotIn(self.key, self.b.cookies["kb_harness_session"])
        self.assertEqual(self.b.post("/logout").headers[PAGE_KEY_HEADER], "")
        self.assertEqual(self.b.get("/thing", headers={PAGE_KEY_HEADER: self.key}).status_code, 401)


if __name__ == "__main__":
    unittest.main()
