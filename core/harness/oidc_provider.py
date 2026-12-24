"""The harness as a sign-in service (OpenID Connect) for the maintainer's own apps.

An app that is connected here never sees the harness password or session. It sends the browser to
`/oidc/authorize`, gets a one-use code back at an address registered in advance, and trades the code
(with its secret and PKCE proof) for a signed token that says who signed in: one stable, random id,
and nothing else about the maintainer.

Everything lives in `oidc.json` in the harness's private config folder (mode 600): the signing key, that
id, and the connected apps with hashes of their secrets. Without that file these addresses don't exist.
It is separate from config.json because the server keeps that one in memory and saves it whole.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote, urlencode, urlsplit

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from .auth import COOKIE_NAME, check_tailscale_user, session_of, verify_session_token
from .config import write_private_json

CODE_SECONDS = 60
TOKEN_SECONDS = 300
MAX_CODES = 200
_CLIENT_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
_CHALLENGE = re.compile(r"[A-Za-z0-9_-]{43}")
_VERIFIER = re.compile(r"[A-Za-z0-9._~-]{43,128}")
ASK_PAGE = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="color-scheme" content="dark">
<style>body{background:#05060c;color:#2de2f5;font:16px "Share Tech Mono",monospace;padding:1rem}</style>
<title>Signing in</title><p id="say">Signing in.</p>
<script src="/static/page_key.js"></script><script src="/static/oidc_authorize.js"></script>"""
NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}


def _b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class OidcStore:
    """`oidc.json`. Read again when it changes, so connecting an app needs no restart."""

    def __init__(self, config_dir: Path) -> None:
        self.path = Path(config_dir) / "oidc.json"
        self._seen: tuple[int, int] | None = None
        self._data: dict[str, Any] | None = None

    def load(self) -> dict[str, Any] | None:
        try:
            st = self.path.stat()
        except FileNotFoundError:
            self._seen = self._data = None
            return None
        if (st.st_mtime_ns, st.st_ino) != self._seen:
            self._data = json.loads(self.path.read_text(encoding="utf-8"))
            self._seen = (st.st_mtime_ns, st.st_ino)
        return self._data

    def connect(self, client_id: str, name: str, redirect_uris: list[str], issuer: str) -> tuple[str, str]:
        """Add an app, or give it a new secret. Returns (its secret, the maintainer's id). Only the secret's hash is kept."""
        data = self.load() or {
            "key": rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
            ).decode("ascii"),
            "subject": secrets.token_hex(16),  # no "-": it is passed on command lines
            "clients": {},
        }
        secret = secrets.token_urlsafe(32)
        data["issuer"] = issuer
        data["clients"][client_id] = {"name": name, "secret_sha256": _sha256(secret), "redirect_uris": redirect_uris}
        write_private_json(self.path, data)
        return secret, data["subject"]

    def disconnect(self, client_id: str) -> bool:
        data = self.load()
        if not data or client_id not in data["clients"]:
            return False
        del data["clients"][client_id]
        write_private_json(self.path, data)
        return True


def _public_jwk(key_pem: str) -> dict[str, str]:
    numbers = serialization.load_pem_private_key(key_pem.encode("ascii"), None).public_key().public_numbers()
    n = _b64u(numbers.n.to_bytes((numbers.n.bit_length() + 7) // 8, "big"))
    e = _b64u(numbers.e.to_bytes((numbers.e.bit_length() + 7) // 8, "big"))
    kid = _b64u(hashlib.sha256(json.dumps({"e": e, "kty": "RSA", "n": n}, separators=(",", ":")).encode()).digest())
    return {"kty": "RSA", "use": "sig", "alg": "RS256", "kid": kid, "n": n, "e": e}


def _error(code: str, status: int = 400, text: str = "") -> JSONResponse:
    return JSONResponse({"error": code, **({"error_description": text} if text else {})}, status, headers=NO_STORE)


def _client_login(request: Request, form: dict[str, str]) -> tuple[str, str]:
    """The app's id and secret, from the Authorization header or the form."""
    scheme, _, value = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() == "basic":
        try:
            cid, _, secret = base64.b64decode(value, validate=True).decode("utf-8").partition(":")
            return unquote(cid), unquote(secret)
        except ValueError:
            return "", ""
    return form.get("client_id", ""), form.get("client_secret", "")


def register(app: FastAPI, cfg: Any) -> OidcStore:
    store = OidcStore(cfg.config_dir)
    codes: dict[str, dict[str, Any]] = {}
    lock = threading.Lock()

    @app.get("/.well-known/openid-configuration")
    async def discovery():
        data = store.load()
        if not data:
            return _error("not_found", 404)
        base = data["issuer"]
        return {
            "issuer": base,
            "authorization_endpoint": f"{base}/oidc/authorize",
            "token_endpoint": f"{base}/oidc/token",
            "jwks_uri": f"{base}/oidc/jwks",
            "response_types_supported": ["code"],
            "grant_types_supported": ["authorization_code"],
            "subject_types_supported": ["public"],
            "scopes_supported": ["openid"],
            "id_token_signing_alg_values_supported": ["RS256"],
            "code_challenge_methods_supported": ["S256"],
            "token_endpoint_auth_methods_supported": ["client_secret_basic", "client_secret_post"],
            "prompt_values_supported": ["none"],
            "claims_supported": ["iss", "sub", "aud", "exp", "iat", "auth_time", "nonce"],
            "authorization_response_iss_parameter_supported": True,
        }

    @app.get("/oidc/jwks")
    async def jwks():
        data = store.load()
        return {"keys": [_public_jwk(data["key"])]} if data else _error("not_found", 404)

    @app.get("/oidc/authorize")
    async def authorize(request: Request):
        # The browser arrives by a link, which can't carry the page key (auth.py, `session_of`). So someone who
        # looks signed in gets a small page that asks again, with the key; nothing is decided on the cookie alone.
        return answer(request, asked_with_key=False)

    @app.post("/oidc/authorize")
    async def authorize_with_key(request: Request):
        response = answer(request, asked_with_key=True)
        if response.status_code != 303:
            return response
        return JSONResponse({"go": response.headers["location"]}, headers=NO_STORE)

    def answer(request: Request, asked_with_key: bool) -> Response:
        data = store.load()
        q = request.query_params
        client = data["clients"].get(q.get("client_id", "")) if data else None
        redirect_uri = q.get("redirect_uri", "")
        # Until these two are right there is no address it would be safe to send the browser back to.
        if client is None or redirect_uri not in client["redirect_uris"]:
            return Response("This app isn't connected to the harness, or it asked to come back to an address that isn't registered.", 400, media_type="text/plain")

        def back(**answer: str) -> Response:
            answer["iss"] = data["issuer"]
            if "state" in q:
                answer["state"] = q["state"]
            return RedirectResponse(f"{redirect_uri}?{urlencode(answer)}", 303, headers={**NO_STORE, "Referrer-Policy": "no-referrer"})

        if any(len(q.getlist(name)) > 1 for name in q):
            return back(error="invalid_request", error_description="A parameter is repeated.")
        if q.get("response_type") != "code":
            return back(error="unsupported_response_type")
        if "openid" not in q.get("scope", "").split():
            return back(error="invalid_scope")
        if q.get("code_challenge_method") != "S256" or not _CHALLENGE.fullmatch(q.get("code_challenge", "")):
            return back(error="invalid_request", error_description="PKCE with S256 is required.")

        auth_cfg = cfg.data["auth"]
        check_tailscale_user(request, auth_cfg)
        if not asked_with_key and auth_cfg.get("initialized") and verify_session_token(request.cookies.get(COOKIE_NAME), auth_cfg):
            return HTMLResponse(ASK_PAGE, headers=NO_STORE)
        session = session_of(request, auth_cfg)
        if session is None:
            if q.get("prompt") == "none":
                return back(error="login_required")
            # The normal sign-in page; sso_continue.js comes back here afterwards.
            return RedirectResponse(f"/?continue={quote('/oidc/authorize?' + request.url.query, safe='')}", 303, headers=NO_STORE)

        code = secrets.token_urlsafe(32)
        now = time.monotonic()
        with lock:
            for old in [c for c, v in codes.items() if v["until"] < now]:
                del codes[old]
            while len(codes) >= MAX_CODES:
                del codes[next(iter(codes))]
            codes[code] = {
                "until": now + CODE_SECONDS, "client_id": q["client_id"], "redirect_uri": redirect_uri,
                "challenge": q["code_challenge"], "nonce": q.get("nonce"), "auth_time": int(session["iat"]),
                "version": session["v"],
            }
        return back(code=code)

    @app.post("/oidc/token")
    async def token(request: Request):
        data = store.load()
        if not data:
            return _error("not_found", 404)
        async with request.form(max_files=0, max_fields=20) as raw:
            form = {k: v for k, v in raw.items() if isinstance(v, str)}
        client_id, secret = _client_login(request, form)
        client = data["clients"].get(client_id)
        if not hmac.compare_digest(_sha256(secret), client["secret_sha256"] if client else _sha256("")) or client is None:
            return _error("invalid_client", 401)
        if form.get("grant_type") != "authorization_code":
            return _error("unsupported_grant_type")
        with lock:
            grant = codes.pop(form.get("code", ""), None)  # used up, whatever happens next
        verifier = form.get("code_verifier", "")
        good = (
            grant is not None
            and grant["until"] >= time.monotonic()
            and grant["client_id"] == client_id
            and grant["redirect_uri"] == form.get("redirect_uri")
            and grant["version"] == int(cfg.data["auth"].get("token_version", 1))  # "sign out everywhere" in between
            and _VERIFIER.fullmatch(verifier)
            and hmac.compare_digest(_b64u(hashlib.sha256(verifier.encode("ascii")).digest()), grant["challenge"])
        )
        if not good:
            return _error("invalid_grant")
        now = int(time.time())
        claims = {
            "iss": data["issuer"], "sub": data["subject"], "aud": client_id, "iat": now, "exp": now + TOKEN_SECONDS,
            "auth_time": grant["auth_time"], **({"nonce": grant["nonce"]} if grant["nonce"] else {}),
        }
        id_token = jwt.encode(claims, data["key"], algorithm="RS256", headers={"kid": _public_jwk(data["key"])["kid"]})
        # The standard wants an access token too. Nothing here accepts one, so this one opens nothing.
        return JSONResponse(
            {"access_token": secrets.token_urlsafe(24), "token_type": "Bearer", "expires_in": TOKEN_SECONDS, "scope": "openid", "id_token": id_token},
            headers=NO_STORE,
        )

    return store


def check_return(raw: str) -> str:
    """An app's own address that people are sent back to, with their code: https, or http on this machine."""
    parts = urlsplit(raw)
    local = parts.hostname in ("localhost", "127.0.0.1", "::1")
    if parts.scheme != "https" and not (parts.scheme == "http" and local) or not parts.hostname or not parts.path or parts.query or parts.fragment or parts.username:
        raise ValueError(f"{raw!r} isn't an address to come back to, like https://host/callback (http only on this machine)")
    return raw


def connect_app(store: OidcStore, client_id: str, name: str, returns: list[str], address: str) -> dict[str, Any]:
    """Connect any app that speaks OpenID Connect. The answer holds its secret, which isn't shown again."""
    if not _CLIENT_ID.fullmatch(client_id):
        raise ValueError("An app's id is letters, digits, dots, dashes and underscores, 64 at most.")
    issuer, returns = check_address(address), [check_return(r) for r in returns]
    known = store.load()
    if known and known["clients"] and known["issuer"] != issuer:
        raise ValueError(f"The connected apps know the harness as {known['issuer']}. Use that address, or disconnect them first.")
    secret, subject = store.connect(client_id, name or client_id, returns, issuer)
    return {"ok": True, "issuer": issuer, "client_id": client_id, "client_secret": secret, "comes_back_to": returns, "your_id": subject}


def check_address(raw: str) -> str:
    """`https://host[:port]`, as a browser writes it."""
    parts = urlsplit(raw.strip().rstrip("/"))
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.path or parts.query or parts.fragment or parts.username:
        raise ValueError(f"{raw!r} isn't an address like https://host")
    return f"{parts.scheme}://{parts.netloc.lower()}"
