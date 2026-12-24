"""Authentication, RFC 6238 TOTP, signed session cookies, CSRF, and rate limiting.

Standard library crypto only (hashlib.scrypt, hmac, secrets) so the harness stays
portable across macOS and Linux with minimal third-party dependencies.
"""
import base64
import binascii
import hashlib
import hmac
import io
import json
import secrets
import struct
import time
from collections import defaultdict
from urllib.parse import quote, urlparse

from fastapi import HTTPException, Request, Response, WebSocket
from starlette.requests import HTTPConnection

try:
    import segno
except ImportError:  # pragma: no cover
    segno = None

COOKIE_NAME = "kb_harness_session"
CSRF_HEADER = "x-csrf-token"
PAGE_KEY_HEADER = "X-KB-Page-Key"
WS_PROTOCOL = "kb"
WS_KEY_PREFIX = "kb-key."
LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost", "testclient"}

# Rate limiter: max 8 failed attempts per caller in a 5-minute sliding window.
_FAILED_LOGINS: dict[str, list[float]] = defaultdict(list)
RATE_WINDOW_SEC = 300
RATE_MAX_ATTEMPTS = 8


def hash_password(password: str, salt_hex: str | None = None) -> tuple[str, str]:
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters.")
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return dk.hex(), salt.hex()


def verify_password(password: str, expected_hash_hex: str, salt_hex: str) -> bool:
    if not expected_hash_hex or not salt_hex:
        return False
    try:
        salt = bytes.fromhex(salt_hex)
        dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
        return hmac.compare_digest(dk.hex(), expected_hash_hex)
    except ValueError:
        return False


def generate_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def totp_uri(secret_b32: str, account: str = "maintainer", issuer: str = "KB-Harness") -> str:
    label = quote(f"{issuer}:{account}")
    return f"otpauth://totp/{label}?secret={secret_b32}&issuer={quote(issuer)}&algorithm=SHA1&digits=6&period=30"


def qr_svg_data_uri(payload: str) -> str | None:
    """Render an offline high-contrast scannable SVG QR code as a data: URI."""
    if segno is None or not payload:
        return None
    buf = io.BytesIO()
    qr = segno.make(payload, error="m")
    qr.save(buf, kind="svg", scale=6, border=4, dark="#07090f", light="#ffffff", xmldecl=False)
    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/svg+xml;base64,{encoded}"


def _hotp(secret_b32: str, counter: int, digits: int = 6) -> str:
    cleaned = (secret_b32 or "").strip().upper().replace(" ", "")
    if len(cleaned) < 16:
        raise ValueError("Invalid TOTP secret")
    padded = cleaned + "=" * ((8 - len(cleaned) % 8) % 8)
    key = base64.b32decode(padded, casefold=True)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(code % (10 ** digits)).zfill(digits)


def verify_totp(secret_b32: str, code: str, window: int = 1, now: float | None = None) -> bool:
    cleaned = (code or "").strip().replace(" ", "")
    if not (cleaned.isdigit() and len(cleaned) == 6):
        return False
    ts = int((now if now is not None else time.time()) // 30)
    try:
        for delta in range(-window, window + 1):
            if hmac.compare_digest(_hotp(secret_b32, ts + delta), cleaned):
                return True
    except (ValueError, binascii.Error):
        return False
    return False


def _b64u_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64u_decode(s: str) -> bytes:
    pad = "=" * ((4 - len(s) % 4) % 4)
    return base64.urlsafe_b64decode(s + pad)


def issue_session_token(auth_cfg: dict) -> tuple[str, str]:
    now = int(time.time())
    ttl = int(auth_cfg.get("session_ttl_days", 30)) * 86400
    csrf = secrets.token_urlsafe(24)
    payload = {
        "v": int(auth_cfg.get("token_version", 1)),
        "iat": now,
        "exp": now + ttl,
        "sid": secrets.token_hex(12),
        "csrf": csrf,
    }
    body = _b64u_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    key = auth_cfg["session_secret"].encode("utf-8")
    sig = _b64u_encode(hmac.new(key, body.encode("ascii"), hashlib.sha256).digest())
    return f"{body}.{sig}", csrf


def verify_session_token(token: str | None, auth_cfg: dict) -> dict | None:
    if not token or "." not in token:
        return None
    parts = token.split(".", 1)
    if len(parts) != 2:
        return None
    body, sig = parts
    key = auth_cfg.get("session_secret", "").encode("utf-8")
    if not key:
        return None
    expected = _b64u_encode(hmac.new(key, body.encode("ascii"), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        payload = json.loads(_b64u_decode(body).decode("utf-8"))
    except Exception:
        return None
    if int(payload.get("v", -1)) != int(auth_cfg.get("token_version", 1)):
        return None
    if int(payload.get("exp", 0)) < int(time.time()):
        return None
    return payload


def session_key(payload: dict, auth_cfg: dict, purpose: str) -> str:
    """A secret that belongs to one session and one purpose, and can't be worked out from its cookie."""
    secret = auth_cfg["session_secret"].encode("utf-8")
    return _b64u_encode(hmac.new(secret, f"{purpose}:{payload['sid']}".encode("utf-8"), hashlib.sha256).digest())


def session_of(conn: HTTPConnection, auth_cfg: dict) -> dict | None:
    """The session behind a request or live connection: its cookie and its page key, never the cookie alone.

    Browsers send a cookie to every server on the same host name, whatever its port, so another web server
    opened there receives it. The page key is kept in the page's own storage, which is separate for each port
    (static/page_key.js), so that server can't have it.
    """
    if not auth_cfg.get("initialized"):
        return None
    payload = verify_session_token(conn.cookies.get(COOKIE_NAME), auth_cfg)
    if not payload:
        return None
    supplied = conn.headers.get(PAGE_KEY_HEADER, "")
    if conn.scope["type"] == "websocket":
        supplied = next((p[len(WS_KEY_PREFIX):] for p in conn.scope.get("subprotocols", []) if p.startswith(WS_KEY_PREFIX)), "")
    if not hmac.compare_digest(supplied.encode("utf-8"), session_key(payload, auth_cfg, "page").encode("ascii")):
        return None
    return payload


def _is_trusted_proxy(client_host: str, auth_cfg: dict) -> bool:
    return bool(auth_cfg.get("trust_proxy_headers", True)) and client_host in LOOPBACK_HOSTS


def is_direct_localhost_request(request: Request) -> bool:
    """True ONLY when the connection is directly from loopback with NO proxy/Tailscale forwarding."""
    peer = request.client.host if request.client else ""
    if peer not in LOOPBACK_HOSTS:
        return False
    proxy_headers = (
        "x-forwarded-for",
        "x-forwarded-host",
        "x-forwarded-proto",
        "forwarded",
        "tailscale-user-login",
        "tailscale-user-name",
    )
    for h in proxy_headers:
        if request.headers.get(h):
            return False
    host_hdr = (request.headers.get("host") or "").strip().lower()
    if host_hdr:
        # Strip optional :port (handling IPv6 [::1]:port)
        if host_hdr.startswith("["):
            host_only = host_hdr.split("]", 1)[0].lstrip("[")
        else:
            host_only = host_hdr.split(":", 1)[0]
        if host_only not in LOOPBACK_HOSTS:
            return False
    return True


def is_https_request(request: Request, auth_cfg: dict) -> bool:
    if request.url.scheme == "https":
        return True
    peer = request.client.host if request.client else ""
    if _is_trusted_proxy(peer, auth_cfg) and request.headers.get("x-forwarded-proto", "").lower() == "https":
        return True
    return False


def set_session_cookie(response: Response, token: str, request: Request, auth_cfg: dict) -> None:
    max_age = int(auth_cfg.get("session_ttl_days", 30)) * 86400
    secure = is_https_request(request, auth_cfg)
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=max_age,
        httponly=True,
        secure=secure,
        samesite="strict",
        path="/",
    )
    # The other half, for the page's own storage. Only our own page can read it from the answer.
    response.headers[PAGE_KEY_HEADER] = session_key(verify_session_token(token, auth_cfg), auth_cfg, "page")


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(key=COOKIE_NAME, path="/", httponly=True, samesite="strict")
    response.headers[PAGE_KEY_HEADER] = ""


def client_key(request: Request, auth_cfg: dict | None = None) -> str:
    peer = request.client.host if request.client else "unknown"
    if auth_cfg and _is_trusted_proxy(peer, auth_cfg):
        ts_user = (request.headers.get("tailscale-user-login") or "").strip().lower()
        if ts_user:
            return f"ts:{ts_user}"
        xff = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
        if xff:
            return f"xff:{xff}"
    return peer


def check_rate_limit(key: str) -> None:
    now = time.time()
    recent = [t for t in _FAILED_LOGINS[key] if now - t < RATE_WINDOW_SEC]
    _FAILED_LOGINS[key] = recent
    if len(recent) >= RATE_MAX_ATTEMPTS:
        raise HTTPException(status_code=429, detail="Too many failed login attempts. Wait a few minutes.")


def record_failed_login(key: str) -> None:
    _FAILED_LOGINS[key].append(time.time())


def clear_failed_logins(key: str) -> None:
    _FAILED_LOGINS.pop(key, None)


def check_tailscale_user(request: Request, auth_cfg: dict) -> None:
    allowed = [u.strip().lower() for u in auth_cfg.get("allowed_tailscale_users", []) if u.strip()]
    if not allowed:
        return
    if is_direct_localhost_request(request):
        return
    peer = request.client.host if request.client else ""
    if not _is_trusted_proxy(peer, auth_cfg):
        raise HTTPException(status_code=403, detail="Tailscale allowlist requires trusted loopback proxy.")
    ts_user = (request.headers.get("tailscale-user-login") or "").strip().lower()
    if not ts_user or ts_user not in allowed:
        raise HTTPException(status_code=403, detail="Tailscale user is missing or not in allowed_tailscale_users.")


def require_auth(request: Request, auth_cfg: dict, check_csrf: bool = False) -> dict:
    check_tailscale_user(request, auth_cfg)
    if not auth_cfg.get("initialized"):
        raise HTTPException(status_code=401, detail="Harness authentication is not initialized yet.")
    payload = session_of(request, auth_cfg)
    if not payload:
        raise HTTPException(status_code=401, detail="Authentication required.")
    if check_csrf and request.method.upper() not in ("GET", "HEAD", "OPTIONS"):
        supplied = request.headers.get(CSRF_HEADER, "")
        if not supplied or not hmac.compare_digest(supplied, payload.get("csrf", "")):
            raise HTTPException(status_code=403, detail="Invalid or missing CSRF token.")
    return payload


def verify_ws_auth_and_origin(websocket: WebSocket, auth_cfg: dict) -> dict | None:
    if not auth_cfg.get("initialized"):
        return None
    peer = websocket.client.host if websocket.client else ""
    allowed = [u.strip().lower() for u in auth_cfg.get("allowed_tailscale_users", []) if u.strip()]
    if allowed:
        is_direct_ws = (
            peer in LOOPBACK_HOSTS
            and not websocket.headers.get("x-forwarded-for")
            and not websocket.headers.get("x-forwarded-host")
            and not websocket.headers.get("tailscale-user-login")
        )
        if not is_direct_ws:
            if not _is_trusted_proxy(peer, auth_cfg):
                return None
            ts_user = (websocket.headers.get("tailscale-user-login") or "").strip().lower()
            if not ts_user or ts_user not in allowed:
                return None

    origin = (websocket.headers.get("origin") or "").strip()
    if not origin:
        return None
    parsed = urlparse(origin)
    origin_host = parsed.netloc.lower()
    origin_scheme = parsed.scheme.lower()

    trusted = _is_trusted_proxy(peer, auth_cfg)
    req_host = (
        (websocket.headers.get("x-forwarded-host") if trusted else None)
        or websocket.headers.get("host")
        or ""
    ).split(",")[0].strip().lower()
    if not req_host or origin_host != req_host:
        return None

    expected_scheme = (
        (websocket.headers.get("x-forwarded-proto") if trusted else None)
        or ("https" if websocket.url.scheme == "wss" else "http")
    ).split(",")[0].strip().lower()
    if origin_scheme != expected_scheme:
        return None

    return session_of(websocket, auth_cfg)
