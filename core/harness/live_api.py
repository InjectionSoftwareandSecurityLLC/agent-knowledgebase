"""KB Assistant voice over LiveKit, on one of two engines, plus new-chat launch defaults.

Engines (the maintainer swaps between them with one switch in the Voice view; both stay up, so a
swap is instant; the saved `engine` is only the default a new page starts on):
- local: Whisper speech-to-text and the macOS `say` voice, on a LiveKit server on this Mac
  (`livekit-server`, supervised here). Browsers reach it through this harness: signaling is
  proxied at /lk/rtc (same origin, same login), media goes straight to this Mac (LAN or tailnet).
- cloud: the maintainer's ElevenLabs voice + LiveKit's hosted speech-to-text, in a LiveKit Cloud
  room; optionally Gemini answers general questions that don't need the harness. If the browser
  can't open media to LiveKit Cloud (some browser setups can't), the same call runs on this Mac's
  server instead, with the same voice.
Two workers (core/harness/livekit_agent/): one registered on this Mac's server (runs both voice
pipelines, chosen per call) and one on LiveKit Cloud. Both route spoken turns the same way.

- GET  /api/livekit/status     default engine, readiness per engine, workers/server health (no secrets).
- POST /api/livekit/settings   {engine?, general?}: save the default engine / general questions.
- POST /api/livekit/worker     start / stop / restart everything the voice needs.
- POST /api/livekit/session    {session_id, engine?, general}: room tokens for the signed-in user,
                               as `routes` to try in order. Each token dispatches
                               the `kb-harness` worker with {session_id, bridge_url}; the
                               browser switches chats mid-call through its participant
                               attribute `kb.session_id` (and answers the worker's kb.control RPC).
- POST /api/livekit/bridge/turn  for the worker only: loopback + a per-worker random token. Runs
                               one spoken turn in a harness chat and streams NDJSON events:
                               ack (the model's first narration), working (keep-alive), reply
                               (the closing spoken brief) or error.
- GET  /api/livekit/bridge/chats for the worker only: recent chats, for "switch to …" commands.
- WS   /lk/rtc, /lk/rtc/v1 (+ GET …/validate)  local engine's signaling proxy.
- GET/POST /api/settings/launch  default model and start mode (plan/edit/auto) for new chats.

Secrets live only in ~/.config/kb-harness/livekit.json (mode 600). Room tokens are signed here
with the stdlib (HS256), so the harness itself needs no LiveKit SDK; the worker runs from the
repo's .venv (core/harness/requirements-livekit.txt).
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import threading
import time
from pathlib import Path
from typing import Any
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from fastapi import HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import PlainTextResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from .auth import WS_PROTOCOL, verify_ws_auth_and_origin
from .config import KB_ROOT, ensure_private_dir
from .livekit_agent import custom_voice
from .livekit_agent.config import ENGINES, LOCAL_PORT, ConfigError, _build, config_status, ensure_local_keys
from .voice import clean_for_speech
from .voice_assets import LIVE_FILES, missing as missing_assets

AGENT_NAME = os.environ.get("KB_LIVE_AGENT_NAME") or "kb-harness"  # live_check uses its own
TOKEN_TTL_SECONDS = 6 * 3600
MODES = ("plan", "edit", "auto")
LOOPBACK = ("127.0.0.1", "::1", "localhost")
MAX_FRAME_BYTES = 2_000_000
KEEP_FRAMES = 30
FRAME_MAX_AGE_SECONDS = 24 * 3600
INTERRUPT_TEXT = "Interrupting that chat with your new request."
DEFAULT_GREETING = "KB Assistant here."
CAMERA_NOTE = (
    "\n\n[KB-HARNESS CAMERA] The user's camera was on while they spoke; the frame is at {path}. "
    "Open it only if the request is about what they can see or show."
)
_ID_RE = re.compile(r"^[A-Za-z0-9_.:/-]{1,200}$")


# --------------------------------------------------------------------------- helpers

def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def mint_token(
    api_key: str,
    api_secret: str,
    *,
    identity: str,
    name: str,
    room: str,
    attributes: dict[str, str],
    dispatch_metadata: str,
    ttl: int = TOKEN_TTL_SECONDS,
) -> str:
    """A LiveKit access token (HS256 JWT) that joins `room` and dispatches the harness agent."""
    now = int(time.time())
    claims = {
        "iss": api_key,
        "sub": identity,
        "name": name,
        "nbf": now - 10,
        "exp": now + ttl,
        "video": {
            "room": room,
            "roomJoin": True,
            "canPublish": True,
            "canSubscribe": True,
            "canPublishData": True,
            "canUpdateOwnMetadata": True,
        },
        "attributes": attributes,
        "roomConfig": {"agents": [{"agentName": AGENT_NAME, "metadata": dispatch_metadata}]},
    }
    header = _b64url(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    payload = _b64url(json.dumps(claims, separators=(",", ":")).encode())
    sig = hmac.new(api_secret.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64url(sig)}"


def spoken_brief(text: str) -> str:
    """The part of a reply that is read aloud; mirrors spokenBrief() in static/voice.js."""
    t = re.sub(r"```[\s\S]*?```", "\n\n", text or "")
    paras = [p.strip() for p in re.split(r"\n\s*\n", t)]
    paras = [p for p in paras if p and not re.match(r"^(#|[-*+]\s|\d+[.)]\s|\|)", p)]
    first = paras[0] if paras else ""
    # A sentence ends at . ! ? followed by space or the end, so "server.py" stays whole.
    sentences = re.findall(r"\S.*?(?:[.!?]+[\"')\]]*(?=\s|$)|$)", first, re.S) or [first]
    out = " ".join(x.strip() for x in sentences[:3]).strip()
    if len(out) > 420:
        out = re.sub(r"\s+\S*$", "", out[:420]) + "…"
    return clean_for_speech(out)


def first_ack(buf: dict | None) -> str:
    """The model's first narration (its acknowledgment before tool use), as speech."""
    for entry in (buf or {}).get("narration", []):
        text = str(entry.get("text") or "")
        if text and not text.startswith("⚠"):  # harness notes (parallel clashes) aren't acks
            return spoken_brief(text)
    return ""


def _sanitize(line: str) -> str:
    return re.sub(r"[A-Za-z0-9_\-]{24,}", "[…]", line or "")[:300]


# --------------------------------------------------------------------------- worker process

class Worker:
    """Supervises one LiveKit worker (`python -m core.harness.livekit_agent.agent start`),
    registered on one server: `local` (this Mac) or `cloud` (LiveKit Cloud)."""

    def __init__(self, config_dir: Path, server: str = "local"):
        self.server = server
        name = "livekit_worker" if server == "local" else "livekit_worker_cloud"
        self.log_path = ensure_private_dir(Path(config_dir) / "logs") / f"{name}.log"
        self.pid_path = Path(config_dir) / f"{name}.pid"
        self.python = KB_ROOT / ".venv" / "bin" / "python"
        self.proc: subprocess.Popen | None = None
        self.token = ""
        self._log_offset = 0
        self._registered = False
        self.started_at = 0.0
        self.last_error = ""
        self._deps: bool | None = None
        self._lock = threading.Lock()
        self._kill_stale()

    def _kill_stale(self) -> None:
        try:
            pid = int(self.pid_path.read_text().strip())
        except (OSError, ValueError):
            return
        try:
            out = subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True,
                                 text=True, timeout=5).stdout
            if "livekit_agent.agent" in out:
                os.killpg(pid, signal.SIGTERM)
        except (OSError, subprocess.SubprocessError):
            pass
        self.pid_path.unlink(missing_ok=True)

    def invalidate_deps(self) -> None:
        self._deps = None
        self._local_deps = None

    def deps_ok(self) -> bool:
        if self._deps is not True:
            if not self.python.exists():
                self._deps = False
            else:
                try:
                    r = subprocess.run(
                        [str(self.python), "-c", "import livekit.agents, livekit.plugins.elevenlabs"],
                        capture_output=True, timeout=60,
                    )
                    self._deps = r.returncode == 0
                except (OSError, subprocess.SubprocessError):
                    self._deps = False
        return bool(self._deps)

    def local_deps_ok(self) -> bool:
        if getattr(self, "_local_deps", None) is not True:
            try:
                r = subprocess.run([str(self.python), "-c", "import faster_whisper"], capture_output=True, timeout=60)
                self._local_deps = r.returncode == 0
            except (OSError, subprocess.SubprocessError):
                self._local_deps = False
        return bool(self._local_deps)

    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def _tail(self) -> str:
        try:
            with open(self.log_path, "rb") as f:
                f.seek(max(0, f.seek(0, 2) - 4000))
                lines = [ln for ln in f.read().decode("utf-8", "replace").splitlines() if ln.strip()]
            return _sanitize(lines[-1]) if lines else ""
        except OSError:
            return ""

    def snapshot(self) -> dict:
        running = self.running()
        if not running and self.proc is not None and not self.last_error:
            self.last_error = f"Worker exited ({self.proc.returncode}). {self._tail()}".strip()
        return {
            "running": running,
            "pid": self.proc.pid if running else None,
            "server": self.server,
            "registered": self.registered(),
            "uptime_seconds": round(time.time() - self.started_at) if running else 0,
            "last_error": self.last_error,
            "log": str(self.log_path),
        }

    def start(self, token: str) -> None:
        with self._lock:
            if self.running() and self.token == token:
                return
        if self.running():
            self.stop()
        with self._lock:
            if not self.deps_ok():
                self.last_error = ("Worker dependencies missing: run "
                                   ".venv/bin/pip install -r core/harness/requirements-livekit.txt")
                raise RuntimeError(self.last_error)
            if self.log_path.exists() and self.log_path.stat().st_size > 5_000_000:
                self.log_path.unlink()
            self.token = token
            env = dict(os.environ, KB_HARNESS_BRIDGE_TOKEN=self.token, KB_LIVE_SERVER=self.server,
                       KB_HARNESS_PID=str(os.getpid()), PYTHONUNBUFFERED="1", TQDM_DISABLE="1")
            for name in ("LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET"):
                env.pop(name, None)  # the worker picks its server from KB_LIVE_SERVER
            self._log_offset = self.log_path.stat().st_size if self.log_path.exists() else 0
            self._registered = False
            fd = os.open(self.log_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            try:
                self.proc = subprocess.Popen(
                    [str(self.python), "-m", "core.harness.livekit_agent.agent", "start"],
                    cwd=str(KB_ROOT), env=env, stdin=subprocess.DEVNULL, stdout=fd,
                    stderr=subprocess.STDOUT, start_new_session=True,
                )
            finally:
                os.close(fd)
            self.started_at = time.time()
            self.last_error = ""
            self.pid_path.write_text(str(self.proc.pid))

    def registered(self) -> bool:
        """True once this run of the worker has registered with its LiveKit server (it logs it)."""
        if not self._registered and self.running():
            try:
                with open(self.log_path, "rb") as f:
                    f.seek(self._log_offset)
                    self._registered = b'"registered worker"' in f.read()
            except OSError:
                pass
        return self._registered and self.running()

    def wait_registered(self, timeout: float = 25.0) -> bool:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if self.registered():
                return True
            if not self.running():
                return False
            time.sleep(0.3)
        return False

    def stop(self) -> None:
        with self._lock:
            proc, self.proc = self.proc, None
            self.token = ""
            self._registered = False
            self.pid_path.unlink(missing_ok=True)
            if proc is None or proc.poll() is not None:
                return
            try:
                os.killpg(proc.pid, signal.SIGTERM)
                proc.wait(timeout=4)  # a worker mid-call drains for up to an hour; don't wait for that
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait(timeout=3)
                except (OSError, subprocess.TimeoutExpired):
                    pass
            except OSError:
                pass


class LocalServer:
    """Supervises `livekit-server` for the local engine.

    Signaling listens on 127.0.0.1 only (browsers come through the harness proxy); media uses
    one UDP port (7882) and a TCP fallback (7881) on every interface, so phones on the LAN or
    tailnet can reach it. The key pair is generated once into the private livekit.json.
    """

    TCP_PORT = int(os.environ.get("KB_LIVEKIT_TCP_PORT") or (LOCAL_PORT + 1))
    UDP_PORT = int(os.environ.get("KB_LIVEKIT_UDP_PORT") or (LOCAL_PORT + 2))

    def __init__(self, config_dir: Path):
        self.dir = Path(config_dir)
        self.yaml_path = self.dir / "livekit_local.yaml"
        self.log_path = ensure_private_dir(self.dir / "logs") / "livekit_server.log"
        self.pid_path = self.dir / "livekit_server.pid"
        self.proc: subprocess.Popen | None = None
        self.last_error = ""
        self._lock = threading.Lock()
        self._kill_stale()

    @staticmethod
    def binary() -> str:
        home_bin = str(Path.home() / ".local" / "bin" / "livekit-server")
        return shutil.which("livekit-server") or next(
            (p for p in ("/opt/homebrew/bin/livekit-server", "/usr/local/bin/livekit-server", home_bin) if Path(p).exists()), "")

    def _kill_stale(self) -> None:
        try:
            pid = int(self.pid_path.read_text().strip())
        except (OSError, ValueError):
            return
        try:
            out = subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True, timeout=5).stdout
            if "livekit-server" in out:
                os.kill(pid, signal.SIGTERM)
                # Wait until it's gone: a new server started beside a draining one can share the
                # port, and calls that land on the old one never get KB Assistant.
                for _ in range(25):
                    time.sleep(0.2)
                    os.kill(pid, 0)
                os.kill(pid, signal.SIGKILL)
        except (OSError, subprocess.SubprocessError):
            pass  # (os.kill(pid, 0) raising means it exited)
        self.pid_path.unlink(missing_ok=True)

    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    @staticmethod
    def healthy() -> bool:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{LOCAL_PORT}/", timeout=1.5) as r:
                return r.status == 200
        except (OSError, urllib.error.URLError):
            return False

    @staticmethod
    def _saved_node_ip() -> str:
        try:
            from .livekit_agent.config import CONFIG_PATH as LK_CONFIG_PATH
            if LK_CONFIG_PATH.is_file():
                d = json.loads(LK_CONFIG_PATH.read_text(encoding="utf-8"))
                if isinstance(d, dict):
                    return str(d.get("local_node_ip") or "").strip()
        except Exception:
            pass
        return ""

    @classmethod
    def effective_node_ip(cls) -> str:
        node_ip = (os.environ.get("KB_LIVEKIT_NODE_IP") or "").strip() or cls._saved_node_ip()
        if not node_ip and Path("/.dockerenv").exists():
            return "127.0.0.1"
        return node_ip

    def _write_yaml(self, key: str, secret: str) -> None:
        tcp_port = int(os.environ.get("KB_LIVEKIT_TCP_PORT") or self.TCP_PORT)
        udp_port = int(os.environ.get("KB_LIVEKIT_UDP_PORT") or self.UDP_PORT)
        in_docker = Path("/.dockerenv").exists()
        node_ip = self.effective_node_ip()
        node_ip_line = f'  node_ip: "{node_ip}"\n' if node_ip else ""
        ips_block = (
            ""
            if node_ip
            else "  ips:\n    includes: [10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, 100.64.0.0/10]\n"
        )
        bind_addr = "0.0.0.0" if in_docker else "127.0.0.1"
        text = (
            f"port: {LOCAL_PORT}\n"
            f'bind_addresses: ["{bind_addr}"]\n'
            "rtc:\n"
            f"  tcp_port: {tcp_port}\n"
            f"  udp_port: {udp_port}\n"
            "  use_external_ip: false\n"
            f"{node_ip_line}"
            f"{ips_block}"
            "keys:\n"
            f"  {key}: {secret}\n"
            "logging:\n  level: info\n"
        )
        fd = os.open(self.yaml_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)

    def snapshot(self) -> dict:
        running = self.running()
        if not running and self.proc is not None and not self.last_error:
            self.last_error = f"LiveKit server exited ({self.proc.returncode})."
        return {"installed": bool(self.binary()), "running": running, "last_error": self.last_error,
                "log": str(self.log_path)}

    def _spawn(self, binary: str) -> None:
        fd = os.open(self.log_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            self.proc = subprocess.Popen(
                [binary, "--config", str(self.yaml_path)], cwd=str(self.dir),
                stdin=subprocess.DEVNULL, stdout=fd, stderr=subprocess.STDOUT, start_new_session=True,
            )
        finally:
            os.close(fd)
        self.pid_path.write_text(str(self.proc.pid))

    def start(self, wait: float = 20.0) -> None:
        """Start (or keep) our server and return once IT answers. A server still shutting down
        on the port (an engine switch, a restart) answers health checks too, so only our own
        live process counts; if ours exits because the port is still taken, try again."""
        with self._lock:
            if self.running() and self.healthy():
                return
            binary = self.binary()
            if not binary:
                self.last_error = "LiveKit server isn't installed: brew install livekit"
                raise RuntimeError(self.last_error)
            ensure_local_keys()
            lk, _, _ = _build()
            self._write_yaml(lk.local_api_key, lk.local_api_secret)
            if self.log_path.exists() and self.log_path.stat().st_size > 5_000_000:
                self.log_path.unlink()
            self.last_error = ""
            # Another server still on the port (one shutting down after a restart): let it go
            # first. Two servers can share the port, and a call on the old one gets no KB Assistant.
            if not self.running():
                clear_by = time.monotonic() + 10
                while self.healthy() and time.monotonic() < clear_by:
                    time.sleep(0.3)
            deadline = time.monotonic() + wait
            attempts = 0
            while time.monotonic() < deadline:
                if not self.running():
                    if attempts >= 5:
                        break
                    if attempts and self.healthy():
                        time.sleep(0.5)  # another server still holds the port; let it finish
                        continue
                    attempts += 1
                    self._spawn(binary)
                    time.sleep(0.4)
                    continue
                if self.healthy():
                    time.sleep(0.6)  # a bind failure exits within a moment: make sure it's ours
                    if self.running():
                        return
                    continue
                time.sleep(0.25)
            self.last_error = "LiveKit server didn't start; see " + str(self.log_path)
            raise RuntimeError(self.last_error)

    def stop(self) -> None:
        with self._lock:
            proc, self.proc = self.proc, None
            if proc is not None and proc.poll() is None:
                try:
                    proc.terminate()
                    proc.wait(timeout=3)  # it drains open rooms on SIGTERM; a call is ending anyway
                except subprocess.TimeoutExpired:
                    proc.kill()
                    try:
                        proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        pass
                except OSError:
                    pass
            self.pid_path.unlink(missing_ok=True)


# --------------------------------------------------------------------------- frames

def save_frame(frames_dir: Path, session_id: str, frame_b64: str) -> str:
    """Store a camera JPEG privately for the chat's agent to open; prune old frames."""
    try:
        data = base64.b64decode(frame_b64, validate=True)
    except (ValueError, TypeError):
        return ""
    if not data.startswith(b"\xff\xd8") or len(data) > MAX_FRAME_BYTES:
        return ""
    ensure_private_dir(frames_dir)
    safe_sid = re.sub(r"[^A-Za-z0-9_-]", "", session_id)[:16] or "chat"
    path = frames_dir / f"{safe_sid}-{int(time.time() * 1000)}.jpg"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    now = time.time()
    frames = sorted(frames_dir.glob("*.jpg"), key=lambda p: p.stat().st_mtime, reverse=True)
    for i, old in enumerate(frames):
        if i >= KEEP_FRAMES or now - old.stat().st_mtime > FRAME_MAX_AGE_SECONDS:
            old.unlink(missing_ok=True)
    return str(path)


# --------------------------------------------------------------------------- API

class LiveSettingsRequest(BaseModel):
    engine: str | None = Field(None, pattern="^(local|cloud)$")
    general: bool | None = None
    tts_mode: str | None = Field(None, pattern="^(auto|system|custom|elevenlabs)$")
    greeting_enabled: bool | None = None
    greeting_text: str | None = Field(None, max_length=160)
    greetings: list[str] | None = Field(None, max_length=12)
    prewarm: bool = False


class WorkerRequest(BaseModel):
    action: str = Field(pattern="^(start|stop|restart)$")


class VoiceInstallRequest(BaseModel):
    engine: str | None = None
    components: list[str] | None = None


class LiveNodeIpRequest(BaseModel):
    node_ip: str = ""


class LiveCredentialsRequest(BaseModel):
    google_api_key: str = ""
    livekit_url: str = ""
    api_key: str = ""
    api_secret: str = ""
    eleven_api_key: str = ""
    voice_id: str = ""


class LiveSessionRequest(BaseModel):
    session_id: str = Field("", max_length=64)
    engine: str | None = Field(None, pattern="^(local|cloud)$")
    general: bool = False
    tts_mode: str = Field("auto", pattern="^(auto|system|custom|elevenlabs)$")


class CustomVoiceUploadRequest(BaseModel):
    audio_b64: str = Field(..., max_length=35_000_000)
    filename: str = Field("sample.mp3", max_length=120)
    name: str = Field("", max_length=60)
    transcript: str = Field("", max_length=1000)


class CustomVoicePreviewRequest(BaseModel):
    text: str = Field("KB Assistant here. Your custom local voice is ready.", max_length=300)
    voice_id: str = Field("", max_length=48)


class CustomVoiceSelectRequest(BaseModel):
    voice_id: str = Field(..., min_length=1, max_length=48)


class CustomVoiceRenameRequest(BaseModel):
    voice_id: str = Field(..., min_length=1, max_length=48)
    name: str = Field(..., min_length=1, max_length=60)


class CustomVoiceEngineRequest(BaseModel):
    engine: str = Field(..., min_length=1, max_length=32)


class BridgeTurnRequest(BaseModel):
    session_id: str = Field(max_length=64)
    text: str = Field(max_length=4000)
    frame_b64: str = Field("", max_length=3_000_000)
    interrupt: bool = True
    queue: bool = False


class BridgeCancelRequest(BaseModel):
    session_id: str = Field(max_length=64)


VOICE_RELAY = "the user's voice assistant"


class BridgeAgentsRequest(BaseModel):
    op: str = "list"
    agent: str = ""
    text: str = ""


class BridgeRenameRequest(BaseModel):
    session_id: str = Field(max_length=64)
    title: str = Field(..., min_length=1, max_length=120)


class ClientLogRequest(BaseModel):
    events: list[dict] = Field(default_factory=list, max_length=200)


class WakeTemplatesRequest(BaseModel):
    templates: dict = Field(default_factory=dict)
    threshold: float | None = None


class TextChatRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000)
    session_id: str = Field("", max_length=64)
    general: bool = False
    image_b64: str = Field("", max_length=2_500_000)


class LaunchRequest(BaseModel):
    adapter: str = Field("auto", max_length=64)
    model: str = Field("auto", max_length=200)
    mode: str = Field("edit", pattern="^(plan|edit|auto)$")


DEFAULT_LAUNCH = {"adapter": "auto", "model": "auto", "mode": "edit"}



def _gemini_today() -> dict:
    """General questions' Gemini requests today (counts only, per model; see livekit_agent/usage.py)."""
    try:
        from .livekit_agent import config as lk_config, usage
        try:
            lk_cfg, _, _ = lk_config._build()
            pool = lk_cfg.gemini_pool()
        except Exception:
            pool = lk_config.Config().gemini_pool()
        return usage.snapshot(pool=pool)
    except Exception:
        return {"day": "", "models": {}, "pool": [], "ready_count": 0, "total": 0}

class LiveController:
    def __init__(self, cfg, hub, store):
        self.cfg = cfg
        self.hub = hub
        self.store = store
        self.worker = Worker(cfg.config_dir, "local")        # on this Mac's server: both pipelines
        self.cloud_worker = Worker(cfg.config_dir, "cloud")  # on LiveKit Cloud: the cloud pipeline
        self.local = LocalServer(cfg.config_dir)
        self.bridge_token = secrets.token_urlsafe(32)
        self.frames_dir = Path(cfg.config_dir) / "live_frames"
        self._origin, self._origin_at = "", -1e9
        self._starting: asyncio.Task | None = None
        self._voice_locks: dict[str, asyncio.Lock] = {}

    # settings ---------------------------------------------------------------
    def _settings(self) -> dict:
        return self.cfg.data.get("livekit") or {}

    def engine(self) -> str:
        e = self._settings().get("engine")
        return e if e in ENGINES else "local"

    def chosen(self) -> bool:
        """True once the maintainer picked an engine (or used the old on switch): start it at boot."""
        s = self._settings()
        return s.get("engine") in ENGINES or bool(s.get("enabled"))

    def general(self) -> bool:
        return bool(self._settings().get("general"))

    def greeting_enabled(self) -> bool:
        val = self._settings().get("greeting_enabled", True)
        return True if val is None else bool(val)

    def greetings(self) -> list[str]:
        raw_list = self._settings().get("greetings")
        out: list[str] = []
        if isinstance(raw_list, list):
            for item in raw_list:
                c = " ".join(str(item or "").split()).strip()[:160]
                if c and c not in out:
                    out.append(c)
        if not out:
            raw = str(self._settings().get("greeting_text") or "").strip()
            c = " ".join(raw.split())[:160] or DEFAULT_GREETING
            out.append(c)
        return out[:12]

    def greeting_text(self) -> str:
        return self.greetings()[0]

    def _prewarm_all_greetings(self) -> None:
        for g in self.greetings():
            custom_voice.prewarm_phrase(g)

    def prewarm_greeting_soon(self) -> None:
        if not (self.greeting_enabled() and custom_voice.is_available() and custom_voice.is_configured()):
            return
        missing = [g for g in self.greetings() if not custom_voice.is_phrase_cached(g)]
        if not missing:
            return
        try:
            asyncio.get_running_loop()
            asyncio.ensure_future(asyncio.to_thread(self._prewarm_all_greetings))
        except RuntimeError:
            pass

    def connect_src(self) -> str:
        """Extra CSP connect-src for the LiveKit Cloud project's https endpoints."""
        now = time.monotonic()
        if now - self._origin_at > 30:
            self._origin_at = now
            try:
                url = _build()[0].livekit_url
            except ConfigError:
                url = ""
            host = urlsplit(url).hostname if url.startswith(("wss://", "https://")) else None
            self._origin = f" https://{host}" if host and re.fullmatch(r"[A-Za-z0-9.-]+", host) else ""
        return self._origin

    def launch(self) -> dict:
        saved = self.cfg.data.get("launch") or {}
        return {k: str(saved.get(k) or v) for k, v in DEFAULT_LAUNCH.items()}

    def missing_components(self, engine: str) -> list[str]:
        """Which auto-installable components are missing for `engine`."""
        miss: list[str] = []
        if not self.worker.deps_ok() or (engine == "local" and not self.worker.local_deps_ok()):
            miss.append("worker")
        if missing_assets(LIVE_FILES):
            miss.append("assets")
        if engine == "local" and not LocalServer.binary():
            miss.append("server")
        return miss

    def problems(self, engine: str) -> list[str]:
        """Plain reasons an engine can't run yet (empty = ready)."""
        out = []
        if not self.worker.deps_ok():
            out.append("Voice worker dependencies not installed yet.")
        if missing_assets(LIVE_FILES):
            out.append("Browser voice & wake-word assets not downloaded yet.")
        try:
            lk, _, _ = _build()
        except ConfigError as exc:
            return out + [str(exc)]
        if engine == "local":
            if not LocalServer.binary():
                out.append("LiveKit local server not installed yet.")
            if not self.worker.local_deps_ok():
                out.append("Local Whisper speech-to-text not installed yet.")
        else:
            # (This Mac's server is Cloud's fallback route; Cloud works without it.)
            miss = lk.missing("cloud")
            if miss:
                out.append("Add to ~/.config/kb-harness/livekit.json: " + ", ".join(miss))
        return out

    def install_components(self, components: list[str] | None = None, engine: str | None = None) -> dict:
        """One-click installer for missing Voice / LiveKit / Whisper / browser assets."""
        import sys as _sys

        eng = engine if engine in ENGINES else self.engine()
        want = [c for c in (components or self.missing_components(eng)) if c in ("worker", "assets", "server", "custom_voice")]
        installed: list[str] = []
        errors: list[str] = []

        if "worker" in want:
            req = KB_ROOT / "core" / "harness" / "requirements-livekit.txt"
            try:
                r = subprocess.run(
                    [_sys.executable, "-m", "pip", "install", "-r", str(req)],
                    capture_output=True, text=True, timeout=300,
                )
                if r.returncode == 0:
                    installed.append("worker")
                else:
                    errors.append(f"Voice worker/Whisper install failed (exit {r.returncode}): {(r.stderr or r.stdout)[-300:].strip()}")
            except (OSError, subprocess.TimeoutExpired) as exc:
                errors.append(f"Voice worker/Whisper install failed: {exc}")

        if "assets" in want:
            try:
                r = subprocess.run(
                    [_sys.executable, "-m", "core.harness.voice_assets"],
                    cwd=str(KB_ROOT), capture_output=True, text=True, timeout=180,
                )
                if r.returncode == 0:
                    installed.append("assets")
                else:
                    errors.append(f"Voice assets download failed (exit {r.returncode}): {(r.stderr or r.stdout)[-300:].strip()}")
            except (OSError, subprocess.TimeoutExpired) as exc:
                errors.append(f"Voice assets download failed: {exc}")

        if "server" in want and not LocalServer.binary():
            if _sys.platform == "darwin":
                brew = shutil.which("brew") or ("/opt/homebrew/bin/brew" if Path("/opt/homebrew/bin/brew").exists() else "")
                if brew:
                    argv = [brew, "install", "livekit"]
                else:
                    argv = None
                    errors.append("Homebrew not found. Install Homebrew first, then run `brew install livekit`.")
            elif _sys.platform.startswith("linux"):
                bash = shutil.which("bash")
                curl = shutil.which("curl")
                if bash and curl:
                    argv = [bash, "-lc", "curl -sSL https://get.livekit.io | bash"]
                else:
                    argv = None
                    errors.append("curl/bash required to install livekit-server on Linux.")
            else:
                argv = None
                errors.append("Local LiveKit server auto-install is supported on macOS and Linux/Docker.")
            if argv:
                try:
                    r = subprocess.run(argv, capture_output=True, text=True, timeout=240)
                    if r.returncode == 0:
                        installed.append("server")
                    else:
                        errors.append(f"LiveKit server install failed (exit {r.returncode}): {(r.stderr or r.stdout)[-300:].strip()}")
                except (OSError, subprocess.TimeoutExpired) as exc:
                    errors.append(f"LiveKit server install failed: {exc}")

        if "custom_voice" in want:
            pkg = custom_voice.recommended_install_pkg()
            timeout_s = 300 if pkg == "mlx-audio" else 600
            # On Debian/Ubuntu Linux containers running as root, ensure OpenMP/audio shared libs exist.
            if _sys.platform.startswith("linux") and hasattr(os, "geteuid") and os.geteuid() == 0 and shutil.which("apt-get"):
                missing_sys = []
                if not shutil.which("ffmpeg"):
                    missing_sys.append("ffmpeg")
                if not (Path("/usr/lib/x86_64-linux-gnu/libgomp.so.1").exists() or Path("/usr/lib/aarch64-linux-gnu/libgomp.so.1").exists()):
                    missing_sys.append("libgomp1")
                if not (Path("/usr/lib/x86_64-linux-gnu/libsndfile.so.1").exists() or Path("/usr/lib/aarch64-linux-gnu/libsndfile.so.1").exists()):
                    missing_sys.append("libsndfile1")
                if missing_sys:
                    try:
                        subprocess.run(["apt-get", "update", "-qq"], capture_output=True, text=True, timeout=120)
                        subprocess.run(
                            ["apt-get", "install", "-y", "--no-install-recommends", *missing_sys],
                            capture_output=True, text=True, timeout=240,
                        )
                    except (OSError, subprocess.TimeoutExpired):
                        pass
            try:
                r = subprocess.run(
                    [_sys.executable, "-m", "pip", "install", pkg],
                    capture_output=True, text=True, timeout=timeout_s,
                )
                if r.returncode == 0:
                    if custom_voice.is_available():
                        installed.append("custom_voice")
                    else:
                        diag = custom_voice.diagnose_install() or f"{pkg} installed, but failed to import in this Python environment."
                        errors.append(diag)
                else:
                    errors.append(f"{pkg} install failed (exit {r.returncode}): {(r.stderr or r.stdout)[-300:].strip()}")
            except (OSError, subprocess.TimeoutExpired) as exc:
                errors.append(f"{pkg} install failed: {exc}")

        self.worker.invalidate_deps()
        self.cloud_worker.invalidate_deps()
        remaining = self.missing_components(eng)
        if remaining and not errors:
            errors.append("Still missing after install: " + ", ".join(remaining))
        return {"ok": len(errors) == 0, "installed": installed, "errors": errors, "status": self.status()}

    def local_up(self) -> bool:
        return self.local.running() and self.worker.registered()

    def cloud_room_up(self) -> bool:
        return self.cloud_worker.registered()

    def ready(self, engine: str) -> bool:
        """Can a call on this engine start right now (on at least one route)?"""
        if engine == "local":
            return self.local_up()
        return not self.problems("cloud") and (self.cloud_room_up() or self.local_up())

    def status(self) -> dict:
        try:
            lk, _, _ = _build()
            cs = config_status(lk)
        except ConfigError as exc:
            lk, cs = None, {"configured": False, "general_ready": False, "config_error": str(exc)}
        engine = self.engine()
        w, cw = self.worker.snapshot(), self.cloud_worker.snapshot()
        srv = self.local.snapshot()
        return {
            "engine": engine,  # the default a new page starts on
            "general": self.general(),
            "general_ready": bool(cs.get("general_ready")),
            "starting": bool(self._starting and not self._starting.done()),
            "active": self.ready(engine),
            "engines": {
                "local": {"problems": self.problems("local"), "installable": bool(self.missing_components("local")),
                          "ready": self.ready("local"), "server": srv,
                          "worker": w, "stt": (lk.local_stt_model if lk else ""), "label": "Local"},
                "cloud": {"problems": self.problems("cloud"), "installable": bool(self.missing_components("cloud")),
                          "ready": self.ready("cloud"),
                          "room": self.cloud_room_up(), "worker": cw, "label": "Cloud"},
            },
            "worker": w if engine == "local" else cw,
            "client_ok": not missing_assets(LIVE_FILES),
            "in_docker": Path("/.dockerenv").exists(),
            "local_node_ip": LocalServer.effective_node_ip(),
            "gemini_today": _gemini_today(),
            "custom_voice": custom_voice.status(),
            "tts_mode": str((self.cfg.data.get("livekit") or {}).get("tts_mode") or "auto"),
            "greeting_enabled": self.greeting_enabled(),
            "greeting_text": self.greeting_text(),
            "greetings": self.greetings(),
            "greetings_cached": (
                {g: custom_voice.is_phrase_cached(g) for g in self.greetings()}
                if custom_voice.is_configured() else {}
            ),
            "greeting_cached": (
                all(custom_voice.is_phrase_cached(g) for g in self.greetings())
                if custom_voice.is_configured() else False
            ),
            "launch": self.launch(),
        }

    # lifecycle --------------------------------------------------------------
    def _activate(self) -> None:
        """Bring up everything both engines need (blocking): this Mac's server and its worker,
        and the LiveKit Cloud worker. Each part that can run, runs; errors go to status()."""
        errors = []
        if not self.problems("local") or not self.problems("cloud"):
            try:
                if LocalServer.binary():
                    self.local.start()
                    self.worker.start(self.bridge_token)
            except RuntimeError as exc:
                errors.append(str(exc))
            if not self.problems("cloud"):
                try:
                    self.cloud_worker.start(self.bridge_token)
                except RuntimeError as exc:
                    errors.append(str(exc))
        # Hand out calls only once a worker can take them (they register within a few seconds).
        for w in (self.worker, self.cloud_worker):
            if w.running() and not w.wait_registered():
                errors.append(w.last_error or "A voice worker didn't come up; see " + str(w.log_path))
        if errors and not (self.ready("local") or self.ready("cloud")):
            raise RuntimeError(errors[0])

    def _all_running(self) -> bool:
        want_local = bool(LocalServer.binary()) and (not self.problems("local") or not self.problems("cloud"))
        want_cloud = not self.problems("cloud")
        return ((not want_local or (self.local.running() and self.worker.running()))
                and (not want_cloud or self.cloud_worker.running()))

    async def activate(self, engine: str | None = None) -> None:
        engine = engine or self.engine()
        if self._starting and not self._starting.done():
            await asyncio.shield(self._starting)
        if self.ready(engine) and self._all_running():
            return
        problems = self.problems(engine)
        if problems:
            raise RuntimeError(problems[0])
        self._starting = asyncio.ensure_future(asyncio.to_thread(self._activate))
        await asyncio.shield(self._starting)
        if not self.ready(engine):
            w = self.worker if engine == "local" else self.cloud_worker
            raise RuntimeError(w.last_error or self.local.last_error or f"The {engine} voice didn't come up.")

    def activate_soon(self) -> None:
        """Start everything in the background; errors show up in status()."""
        async def run():
            try:
                await self.activate()
            except RuntimeError:
                pass
        asyncio.ensure_future(run())

    async def autostart(self) -> None:
        if self.chosen():
            self.activate_soon()
            self.prewarm_greeting_soon()

    async def shutdown(self) -> None:
        await asyncio.gather(asyncio.to_thread(self.worker.stop), asyncio.to_thread(self.cloud_worker.stop),
                             asyncio.to_thread(self.local.stop))

    # bridge -----------------------------------------------------------------
    async def _deliver(self, sid: str, prompt: str, *, interrupt: bool = True) -> dict:
        """Start a spoken turn in the chat. When `interrupt=True`, a turn already running there
        is interrupted like a typed message; when `interrupt=False`, waits for the running turn
        to finish before starting this one. Runs as its own task so the message is still sent if
        the caller hangs up or talks over it."""
        lock = self._voice_locks.setdefault(sid, asyncio.Lock())
        async with lock:
            if not interrupt:
                running = self.hub.active_tasks.get(sid)
                if running is not None and not running.done():
                    try:
                        await asyncio.shield(running)
                    except Exception:
                        pass
            for _ in range(40):
                try:
                    busy_now = self.hub.is_running(sid)
                    if busy_now and not interrupt:
                        await asyncio.sleep(0.5)
                        continue
                    return await self.hub.start_turn(sid, prompt, voice=True, force=busy_now and interrupt)
                except HTTPException as exc:
                    if exc.status_code != 409:  # a turn slipped in between: retry/interrupt
                        raise
                    await asyncio.sleep(0.25)
            raise HTTPException(status_code=409, detail="The chat kept starting new turns.")

    async def bridge_events(self, sid: str, prompt: str, *, interrupt: bool = True):
        def line(kind: str, text: str = "") -> bytes:
            return (json.dumps({"type": kind, "text": text}) + "\n").encode()

        lock = self._voice_locks.get(sid)
        busy = self.hub.is_running(sid) or bool(lock and lock.locked())
        start = asyncio.ensure_future(self._deliver(sid, prompt, interrupt=interrupt))
        if busy:
            yield line("interrupting" if interrupt else "queued",
                       INTERRUPT_TEXT if interrupt else "Queued behind the current turn.")
        last_ping = time.monotonic()
        while not start.done():
            await asyncio.wait({start}, timeout=0.4)
            if time.monotonic() - last_ping > 15:
                last_ping = time.monotonic()
                yield line("working")
        try:
            user_msg = start.result()
        except HTTPException as exc:
            yield line("error", "That model may train on what it's sent. Send the message in the chat and approve it there first."
                       if exc.status_code == 428 else "I couldn't start that in the chat.")
            return
        task = self.hub.active_tasks.get(sid)
        ack, last_ping = "", time.monotonic()
        wake_fn = getattr(self.hub, "wake_event", None)
        watcher = wake_fn(sid) if callable(wake_fn) else None
        while task is not None and not task.done():
            if watcher is not None:
                watcher.clear()
            if not ack:
                ack = first_ack(self.hub.active_buffers.get(sid))
                if ack:
                    yield line("ack", ack)
            if task.done():
                break
            elapsed = time.monotonic() - last_ping
            if elapsed >= 15:
                last_ping = time.monotonic()
                yield line("working")
            if watcher is not None:
                waiter = asyncio.ensure_future(watcher.wait())
                try:
                    timeout = max(0.05, 15.0 - (time.monotonic() - last_ping))
                    await asyncio.wait({task, waiter}, timeout=timeout,
                                       return_when=asyncio.FIRST_COMPLETED)
                finally:
                    if not waiter.done():
                        waiter.cancel()
                        try:
                            await waiter
                        except BaseException:
                            pass
            else:
                await asyncio.wait({task}, timeout=0.4)
        reply = self.store.first_message_after(sid, int(user_msg["id"]), "assistant") if user_msg else None
        meta = (reply or {}).get("meta") or {}
        if not reply or meta.get("cancelled"):
            yield line("reply", "Stopped.")
        elif meta.get("error"):
            yield line("error", "That chat hit an error. The details are on screen.")
        else:
            brief = spoken_brief(reply.get("content") or "")
            yield line("reply", "" if brief == ack else brief)


def _bridge_url(request: Request) -> str:
    server = request.scope.get("server") or ("127.0.0.1", 8787)
    scheme = "https" if request.scope.get("scheme") in ("https", "wss") else "http"
    return f"{scheme}://127.0.0.1:{int(server[1])}"


def _bridge_ok(live: "LiveController", request: Request) -> bool:
    given = request.headers.get("x-kb-bridge", "")
    host = (request.client.host if request.client else "") or ""
    tokens = [t for t in (live.worker.token, live.cloud_worker.token) if t]
    return host in LOOPBACK and any(hmac.compare_digest(given, t) for t in tokens)


LK_PROXY_PATHS = ("/lk/rtc", "/lk/rtc/v1")


async def _proxy_signaling(websocket: WebSocket, upstream_url: str) -> None:
    """Pipe a browser's LiveKit signaling socket to the local server, frame for frame."""
    import websockets

    try:
        upstream = await websockets.connect(upstream_url, max_size=None, open_timeout=10, ping_interval=None)
    except Exception:
        await websocket.close(code=1011)
        return
    await websocket.accept(subprotocol=WS_PROTOCOL)

    async def down() -> None:
        async for msg in upstream:
            if isinstance(msg, bytes):
                await websocket.send_bytes(msg)
            else:
                await websocket.send_text(msg)

    async def up() -> None:
        while True:
            msg = await websocket.receive()
            if msg.get("type") == "websocket.disconnect":
                return
            if msg.get("bytes") is not None:
                await upstream.send(msg["bytes"])
            elif msg.get("text") is not None:
                await upstream.send(msg["text"])

    tasks = [asyncio.ensure_future(down()), asyncio.ensure_future(up())]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    except (WebSocketDisconnect, Exception):
        pass
    finally:
        for t in tasks:
            t.cancel()
        await upstream.close()
        try:
            await websocket.close()
        except RuntimeError:
            pass


def register(app, cfg, hub, store, require_auth, agent_talk=None) -> LiveController:
    live = LiveController(cfg, hub, store)

    def auth(request: Request, csrf: bool = False):
        require_auth(request, cfg.data["auth"], check_csrf=csrf)

    @app.get("/api/livekit/status")
    async def livekit_status(request: Request):
        auth(request)
        return await asyncio.to_thread(live.status)

    @app.post("/api/livekit/settings")
    async def livekit_settings(body: LiveSettingsRequest, request: Request):
        """Save the default engine (and make sure the voice is up) or turn general questions on/off."""
        auth(request, csrf=True)
        s = cfg.data.setdefault("livekit", {})
        s.pop("enabled", None)
        changed = body.engine is not None and (body.engine != s.get("engine"))
        if body.engine is not None:
            s["engine"] = body.engine
        if body.general is not None:
            s["general"] = bool(body.general)
        if body.tts_mode is not None:
            s["tts_mode"] = body.tts_mode
        greeting_changed = False
        if body.greeting_enabled is not None:
            s["greeting_enabled"] = bool(body.greeting_enabled)
            greeting_changed = True
        if body.greetings is not None:
            cleaned_list: list[str] = []
            for item in body.greetings[:12]:
                c = " ".join(str(item or "").split()).strip()[:160]
                if c and c not in cleaned_list:
                    cleaned_list.append(c)
            if not cleaned_list:
                cleaned_list = [DEFAULT_GREETING]
            s["greetings"] = cleaned_list
            s["greeting_text"] = cleaned_list[0]
            greeting_changed = True
        elif body.greeting_text is not None:
            cleaned = " ".join(body.greeting_text.split()).strip()[:160] or DEFAULT_GREETING
            s["greeting_text"] = cleaned
            cur_list = live.greetings()
            cur_list[0] = cleaned
            s["greetings"] = list(dict.fromkeys(cur_list))[:12]
            greeting_changed = True
        cfg.save()
        if changed or (body.engine is not None and not live.ready(body.engine)):
            live.activate_soon()
        if body.prewarm and live.greeting_enabled() and custom_voice.is_available() and custom_voice.is_configured():
            await asyncio.to_thread(live._prewarm_all_greetings)
        elif greeting_changed or body.tts_mode == "custom":
            live.prewarm_greeting_soon()
        return await asyncio.to_thread(live.status)

    @app.post("/api/livekit/worker")
    async def livekit_worker(body: WorkerRequest, request: Request):
        auth(request, csrf=True)
        if body.action in ("stop", "restart"):
            await live.shutdown()
        if body.action in ("start", "restart"):
            try:
                await live.activate()
            except RuntimeError as exc:
                raise HTTPException(status_code=500, detail=str(exc)) from exc
        return await asyncio.to_thread(live.status)

    @app.post("/api/livekit/install")
    async def livekit_install(body: VoiceInstallRequest, request: Request):
        auth(request, csrf=True)
        res = await asyncio.to_thread(live.install_components, body.components, body.engine)
        if res.get("ok") and not live.problems(body.engine or live.engine()):
            live.activate_soon()
        return res

    @app.post("/api/livekit/node-ip")
    async def livekit_node_ip(body: LiveNodeIpRequest, request: Request):
        auth(request, csrf=True)
        raw_ip = body.node_ip.strip()
        if raw_ip:
            try:
                ipaddress.ip_address(raw_ip)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=f"Invalid IP address: {raw_ip!r}") from exc
        from .livekit_agent.config import CONFIG_PATH as LK_CONFIG_PATH

        LK_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        cur: dict[str, Any] = {}
        if LK_CONFIG_PATH.is_file():
            try:
                d = json.loads(LK_CONFIG_PATH.read_text(encoding="utf-8"))
                if isinstance(d, dict):
                    cur = d
            except Exception:
                cur = {}
        if raw_ip:
            cur["local_node_ip"] = raw_ip
        else:
            cur.pop("local_node_ip", None)
        LK_CONFIG_PATH.write_text(json.dumps(cur, indent=2) + "\n", encoding="utf-8")
        try:
            os.chmod(LK_CONFIG_PATH, 0o600)
        except OSError:
            pass
        if live.local.running():
            def _restart_local() -> None:
                live.local.stop()
                live.local.start()
            try:
                await asyncio.to_thread(_restart_local)
            except Exception as exc:
                raise HTTPException(status_code=500, detail=f"Saved IP, but LiveKit restart failed: {exc}") from exc
        return {"ok": True, "local_node_ip": LocalServer.effective_node_ip(), "status": await asyncio.to_thread(live.status)}

    @app.post("/api/livekit/credentials")
    async def livekit_credentials(body: LiveCredentialsRequest, request: Request):
        auth(request, csrf=True)
        from .livekit_agent.config import CONFIG_PATH as LK_CONFIG_PATH

        LK_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(LK_CONFIG_PATH.parent, 0o700)
        except OSError:
            pass
        cur: dict[str, Any] = {}
        if LK_CONFIG_PATH.is_file():
            try:
                cur = json.loads(LK_CONFIG_PATH.read_text(encoding="utf-8"))
                if not isinstance(cur, dict):
                    cur = {}
            except Exception:
                cur = {}
        updates = {
            "google_api_key": body.google_api_key.strip(),
            "livekit_url": body.livekit_url.strip(),
            "api_key": body.api_key.strip(),
            "api_secret": body.api_secret.strip(),
            "eleven_api_key": body.eleven_api_key.strip(),
            "voice_id": body.voice_id.strip(),
        }
        changed = False
        for k, v in updates.items():
            if v:
                cur[k] = v
                changed = True
        if changed:
            LK_CONFIG_PATH.write_text(json.dumps(cur, indent=2) + "\n", encoding="utf-8")
            try:
                os.chmod(LK_CONFIG_PATH, 0o600)
            except OSError:
                pass
            if not live.problems(live.engine()):
                live.activate_soon()
        return {"ok": True, "changed": changed, "status": await asyncio.to_thread(live.status)}

    @app.post("/api/livekit/session")
    async def livekit_session(body: LiveSessionRequest, request: Request):
        auth(request, csrf=True)
        engine = body.engine or live.engine()
        if body.session_id and not store.get_session(body.session_id):
            raise HTTPException(status_code=404, detail="Session not found.")
        # Free any large PyTorch TTS model from the web server process before the LiveKit
        # worker process loads its own copy, preventing duplicate ~3.5 GB allocations / OOM.
        if engine == "local" and custom_voice.active_engine() in custom_voice.PORTABLE_ENGINES:
            await asyncio.to_thread(custom_voice.unload_model, keep_ready=True)
        try:
            await live.activate(engine)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        lk, _, _ = _build()
        room = f"{lk.room_prefix}{secrets.token_hex(6)}"
        identity = f"kb-user-{secrets.token_hex(4)}"
        general = "1" if (body.general and lk.general_ready()) else "0"
        meta = json.dumps({
            "session_id": body.session_id,
            "bridge_url": _bridge_url(request),
            "engine": engine,
            "greeting_enabled": live.greeting_enabled(),
            "greeting_text": live.greeting_text(),
            "greetings": live.greetings(),
        })

        def route(server: str) -> dict:
            _url, key, secret = lk.server(server)
            eff_tts = body.tts_mode if body.tts_mode != "auto" else str((cfg.data.get("livekit") or {}).get("tts_mode") or "auto")
            attrs = {"kb.session_id": body.session_id, "kb.general": general}
            if eff_tts and eff_tts != "auto":
                attrs["kb.tts_mode"] = eff_tts
            token = mint_token(
                key, secret, identity=identity, name="maintainer", room=room,
                attributes=attrs,
                dispatch_metadata=meta,
            )
            # This Mac's server: the browser connects through this harness (same origin, /lk).
            return {"server": server, "url": "" if server == "local" else lk.livekit_url,
                    "proxy": server == "local", "token": token}

        # Cloud: a LiveKit Cloud room first, this Mac's server as the fallback. Local: this Mac only.
        servers = (["cloud"] if live.cloud_room_up() else []) + (["local"] if live.local_up() else [])
        if engine == "local":
            servers = ["local"]
        routes = [route(x) for x in servers]
        if not routes:
            raise HTTPException(status_code=503, detail=f"The {engine} voice isn't up yet. Try again in a moment.")
        return {**routes[0], "routes": routes, "room": room, "identity": identity, "engine": engine}

    @app.post("/api/livekit/bridge/turn")
    async def livekit_bridge_turn(body: BridgeTurnRequest, request: Request):
        if not _bridge_ok(live, request):
            raise HTTPException(status_code=403, detail="Forbidden.")
        sid = body.session_id
        if not store.get_session(sid):
            raise HTTPException(status_code=404, detail="Session not found.")
        prompt = body.text.strip()
        if not prompt:
            raise HTTPException(status_code=400, detail="Empty turn.")
        if body.frame_b64:
            path = await asyncio.to_thread(save_frame, live.frames_dir, sid, body.frame_b64)
            if path:
                prompt += CAMERA_NOTE.format(path=path)
        if body.queue and hub.is_running(sid):
            await hub.enqueue_prompt(sid, prompt, explicit_allow_push=False, voice=False)
            async def _queued_once():
                yield json.dumps({"type": "queued", "text": "Queued behind the current turn."}) + "\n"
            return StreamingResponse(_queued_once(), media_type="application/x-ndjson")
        return StreamingResponse(
            live.bridge_events(sid, prompt, interrupt=body.interrupt), media_type="application/x-ndjson"
        )

    @app.post("/api/livekit/bridge/cancel")
    async def livekit_bridge_cancel(body: BridgeCancelRequest, request: Request):
        if not _bridge_ok(live, request):
            raise HTTPException(status_code=403, detail="Forbidden.")
        sid = body.session_id
        sess = store.get_session(sid)
        if not sess:
            raise HTTPException(status_code=404, detail="Session not found.")
        cancel_fn = getattr(hub, "cancel_turn", None)
        cancelled = bool(await cancel_fn(sid)) if callable(cancel_fn) else False
        return {"ok": True, "cancelled": cancelled, "title": str(sess.get("title") or "")}

    @app.post("/api/livekit/bridge/agents")
    async def livekit_bridge_agents(body: BridgeAgentsRequest, request: Request):
        if not _bridge_ok(live, request):
            raise HTTPException(status_code=403, detail="Forbidden.")
        if agent_talk is None:
            return {"ok": False, "error": "Agents aren't available here."}
        return await agent_talk.run_command({**body.model_dump(), "relay": VOICE_RELAY})

    @app.post("/api/livekit/bridge/rename")
    async def livekit_bridge_rename(body: BridgeRenameRequest, request: Request):
        if not _bridge_ok(live, request):
            raise HTTPException(status_code=403, detail="Forbidden.")
        sid = body.session_id
        sess = store.get_session(sid)
        if not sess:
            raise HTTPException(status_code=404, detail="Session not found.")
        clean = " ".join(body.title.split()).strip()[:80]
        if not clean:
            raise HTTPException(status_code=400, detail="Title cannot be empty.")
        upd = getattr(store, "update_session", None)
        if callable(upd):
            await asyncio.to_thread(upd, sid, title=clean)
        else:
            sess["title"] = clean
        return {"ok": True, "session_id": sid, "title": clean}

    @app.get("/api/livekit/bridge/chats")
    async def livekit_bridge_chats(request: Request):
        if not _bridge_ok(live, request):
            raise HTTPException(status_code=403, detail="Forbidden.")

        def _snapshot() -> list[dict]:
            rows = store.list_sessions(40)
            list_msgs = getattr(store, "list_messages", None)
            out: list[dict] = []
            for r in rows:
                sid = str(r.get("id") or "")
                if not sid:
                    continue
                last_user, last_brief = "", ""
                if callable(list_msgs):
                    try:
                        msgs = list_msgs(sid, limit=6)
                        for m in reversed(msgs):
                            role = m.get("role")
                            if role == "assistant" and not last_brief:
                                last_brief = spoken_brief(str(m.get("content") or ""))[:220]
                            elif role == "user" and not last_user:
                                last_user = " ".join(str(m.get("content") or "").split())[:140]
                            if last_user and last_brief:
                                break
                    except Exception:
                        pass
                out.append({
                    "id": sid,
                    "title": str(r.get("title") or ""),
                    "adapter": str(r.get("adapter") or ""),
                    "model": str(r.get("model") or ""),
                    "mode": str(r.get("mode") or ""),
                    "theme": str(r.get("theme") or ""),
                    "running": bool(hub.is_running(sid)),
                    "updated_at": str(r.get("updated_at") or ""),
                    "last_user": last_user,
                    "last_brief": last_brief,
                })
            return out

        return {"chats": await asyncio.to_thread(_snapshot)}

    def _sync_voice_to_store(tools_used: list[str] | None = None, turn_id: str = "") -> dict:
        """Mirror voice_history.json (General/Command) into harness.db + FTS5 and stage any
        Efficiency Engine candidates from repeated voice tool usage."""
        from . import chat_import
        from .review_queue import ReviewQueue, detect_turn_efficiencies

        hist_path = Path(os.environ.get("KB_VOICE_HISTORY") or (Path(cfg.config_dir) / "voice_history.json"))
        res = {"ok": True, "synced": 0, "staged": 0}
        if hist_path.is_file() and callable(getattr(store, "upsert_imported_session", None)):
            for sess in chat_import.iter_voice_sessions(hist_path):
                up = store.upsert_imported_session(
                    source=sess["source"],
                    external_id=sess["external_id"],
                    title=sess["title"],
                    adapter=sess["adapter"],
                    model=sess["model"],
                    workspace_id=sess["workspace_id"],
                    created_at=sess["created_at"],
                    updated_at=sess["updated_at"],
                    messages=sess["messages"],
                )
                res["synced"] += int(up.get("messages") or 0)
        if tools_used:
            steps = [{"name": str(t), "label": str(t)} for t in tools_used if t]
            cands = detect_turn_efficiencies(
                steps,
                session_id="voice-assistant-general",
                turn_summary=f"Voice assistant turn {turn_id}".strip(),
            )
            if cands:
                rq = ReviewQueue(Path(cfg.config_dir))
                for c in cands:
                    rq.stage(
                        kind=c.get("kind", "efficiency"),
                        title=c.get("title", "Voice workflow efficiency candidate"),
                        summary=c.get("summary", ""),
                        payload=c.get("payload") or {},
                        source="voice",
                    )
                    res["staged"] += 1
        return res

    def _recall_for_voice(query: str, scope: str = "all", limit: int = 5) -> dict:
        """Search shared harness.db FTS5 (chats + voice + imported CLIs) and KB skills/wiki."""
        from . import kb_cli

        q = (query or "").strip()
        sc = (scope or "all").strip().lower()
        lim = max(1, min(10, int(limit or 5)))
        chat_hits: list[dict] = []
        kb_hits: list[dict] = []
        lines: list[str] = []

        if q and sc in ("all", "chats") and callable(getattr(store, "search_messages", None)):
            try:
                rows = store.search_messages(q, limit=lim)
                for r in rows[:lim]:
                    title = str(r.get("session_title") or r.get("title") or "Chat")
                    src = str(r.get("source") or "harness")
                    snip = " ".join(str(r.get("snippet") or r.get("content") or "").split())[:220]
                    chat_hits.append({"source": src, "title": title, "snippet": snip})
                    lines.append(f"[{src}] {title}: {snip}")
            except Exception:
                pass

        if q and sc in ("all", "kb"):
            try:
                kb_root = Path(__file__).resolve().parents[2]
                res = kb_cli.cmd_search(kb_root, q, limit=lim)
                for h in (res.get("hits") or [])[:lim]:
                    path = str(h.get("path") or "")
                    title = str(h.get("title") or path)
                    snip = " ".join(str(h.get("snippet") or "").split())[:200]
                    kb_hits.append({"path": path, "title": title, "snippet": snip})
                    lines.append(f"[KB] {path} ({title}): {snip}")
            except Exception:
                pass

        summary = "\n".join(lines[: lim * 2]) if lines else f"No matching history or KB entries for '{q}'."
        return {"ok": True, "query": q, "scope": sc, "chat_hits": chat_hits, "kb_hits": kb_hits, "summary": summary}

    @app.post("/api/livekit/bridge/recall")
    async def livekit_bridge_recall(request: Request):
        if not _bridge_ok(live, request):
            raise HTTPException(status_code=403, detail="Forbidden.")
        try:
            body = await request.json()
        except Exception:
            body = {}
        if not isinstance(body, dict):
            body = {}
        return await asyncio.to_thread(
            _recall_for_voice,
            str(body.get("query") or ""),
            str(body.get("scope") or "all"),
            int(body.get("limit") or 5),
        )

    @app.post("/api/livekit/bridge/record_voice")
    async def livekit_bridge_record_voice(request: Request):
        if not _bridge_ok(live, request):
            raise HTTPException(status_code=403, detail="Forbidden.")
        try:
            body = await request.json()
        except Exception:
            body = {}
        if not isinstance(body, dict):
            body = {}
        tools_used = body.get("tools_used") if isinstance(body.get("tools_used"), list) else []
        return await asyncio.to_thread(
            _sync_voice_to_store,
            tools_used,
            str(body.get("turn_id") or ""),
        )

    @app.post("/api/livekit/bridge/colab")
    async def livekit_bridge_colab(request: Request):
        if not _bridge_ok(live, request):
            raise HTTPException(status_code=403, detail="Forbidden.")
        mgr = getattr(app.state, "colab_mgr", None)
        if mgr is None:
            raise HTTPException(status_code=503, detail="Colab GPU controller is not available.")
        try:
            body = await request.json()
        except Exception:
            body = {}
        if not isinstance(body, dict):
            body = {}
        action = str(body.get("action") or "status").strip().lower()
        profile = str(body.get("profile") or "").strip().lower() or None
        minutes = body.get("minutes")
        try:
            if action == "status":
                return await mgr.status(refresh=bool(body.get("refresh", True)))
            if action == "profiles":
                st = await mgr.status(refresh=False)
                return {"ok": True, "signed_in": st["signed_in"], "colab_access": st["colab_access"], "profiles": st["profiles"]}
            if action == "start":
                max_min = int(minutes) if minutes else None
                return await mgr.start(profile=profile or "free", max_minutes=max_min)
            if action == "stop":
                return await mgr.stop(profile=profile)
            if action == "extend":
                mins = int(minutes) if minutes else 60
                return await mgr.extend(minutes=mins, profile=profile)
            if action == "restart":
                return await mgr.restart(profile=profile)
            if action in ("tunnel", "reset_tunnel", "reset-tunnel", "reconnect"):
                return await mgr.reset_tunnel(profile=profile)
            raise HTTPException(status_code=400, detail=f"Unknown Colab action: {action}")
        except HTTPException as exc:
            return {"ok": False, "status_code": exc.status_code, "detail": exc.detail}

    @app.get("/api/livekit/custom-voice")
    async def livekit_custom_voice_status(request: Request):
        auth(request)
        return await asyncio.to_thread(custom_voice.status)

    @app.post("/api/livekit/custom-voice")
    async def livekit_custom_voice_upload(body: CustomVoiceUploadRequest, request: Request):
        auth(request, csrf=True)
        raw_b64 = body.audio_b64.split(",", 1)[-1]
        try:
            raw = base64.b64decode(raw_b64, validate=True)
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Invalid base64 audio data.") from exc
        try:
            st_out = await asyncio.to_thread(
                custom_voice.install_sample, raw, body.filename, name=body.name, transcript=body.transcript
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        if custom_voice.is_available():
            st_out = custom_voice.start_prepare(voice_id=st_out.get("added_id") or None)
        live.prewarm_greeting_soon()
        return st_out

    @app.post("/api/livekit/custom-voice/prepare")
    async def livekit_custom_voice_prepare(request: Request):
        auth(request, csrf=True)
        if not custom_voice.is_available():
            raise HTTPException(status_code=503, detail="Local voice cloning engine is not installed.")
        if not custom_voice.is_configured():
            raise HTTPException(status_code=400, detail="Upload a voice sample first.")
        return await asyncio.to_thread(custom_voice.start_prepare)

    @app.delete("/api/livekit/custom-voice")
    async def livekit_custom_voice_delete(request: Request, voice_id: str = ""):
        auth(request, csrf=True)
        return await asyncio.to_thread(custom_voice.delete_sample, voice_id[:48] or None)

    @app.post("/api/livekit/custom-voice/select")
    async def livekit_custom_voice_select(body: CustomVoiceSelectRequest, request: Request):
        auth(request, csrf=True)
        try:
            st_out = await asyncio.to_thread(custom_voice.select_voice, body.voice_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        if custom_voice.is_available():
            st_out = custom_voice.start_prepare(voice_id=body.voice_id)
        live.prewarm_greeting_soon()
        return st_out

    @app.post("/api/livekit/custom-voice/rename")
    async def livekit_custom_voice_rename(body: CustomVoiceRenameRequest, request: Request):
        auth(request, csrf=True)
        try:
            return await asyncio.to_thread(custom_voice.rename_voice, body.voice_id, body.name)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/livekit/custom-voice/engine")
    async def livekit_custom_voice_engine(body: CustomVoiceEngineRequest, request: Request):
        auth(request, csrf=True)
        try:
            st_out = await asyncio.to_thread(custom_voice.set_engine, body.engine)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if custom_voice.is_available() and custom_voice.is_configured():
            st_out = custom_voice.start_prepare(engine=body.engine)
        live.prewarm_greeting_soon()
        return st_out

    @app.post("/api/livekit/custom-voice/preview")
    async def livekit_custom_voice_preview(body: CustomVoicePreviewRequest, request: Request):
        auth(request, csrf=True)
        if not custom_voice.is_available():
            raise HTTPException(status_code=503, detail="Local voice cloning engine is not installed.")
        if not custom_voice.is_configured():
            raise HTTPException(status_code=400, detail="Upload a voice sample first.")
        if not custom_voice.is_model_ready():
            custom_voice.start_prepare(voice_id=body.voice_id or None)
            raise HTTPException(status_code=409, detail="Voice model is still preparing — wait until it shows Ready.")
        try:
            wav_bytes = await asyncio.to_thread(
                custom_voice.synthesize_wav, body.text, voice_id=body.voice_id or None
            )
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Preview failed: {exc}") from exc
        return Response(content=wav_bytes, media_type="audio/wav")

    async def lk_signal(websocket: WebSocket):
        if not live.local.running():
            await websocket.close(code=4404)
            return
        if not verify_ws_auth_and_origin(websocket, cfg.data["auth"]):
            await websocket.close(code=4401)
            return
        path = websocket.url.path[len("/lk"):]
        query = websocket.url.query
        await _proxy_signaling(websocket, f"ws://127.0.0.1:{LOCAL_PORT}{path}" + (f"?{query}" if query else ""))

    for path in LK_PROXY_PATHS:
        app.add_api_websocket_route(path, lk_signal)

    async def lk_validate(request: Request):
        auth(request)
        path = request.url.path[len("/lk"):]
        url = f"http://127.0.0.1:{LOCAL_PORT}{path}" + (f"?{request.url.query}" if request.url.query else "")

        def fetch() -> tuple[int, str]:
            try:
                with urllib.request.urlopen(url, timeout=5) as r:
                    return r.status, r.read(4000).decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                return e.code, e.read(4000).decode("utf-8", "replace")
            except (OSError, urllib.error.URLError):
                return 503, "LiveKit server unavailable"

        code, text = await asyncio.to_thread(fetch)
        return PlainTextResponse(text, status_code=code)

    for path in LK_PROXY_PATHS:
        app.add_api_route(path + "/validate", lk_validate, methods=["GET"])

    @app.get("/api/livekit/history")
    async def livekit_history(request: Request):
        """KB Assistant's saved voice conversation (livekit_agent/history.py), oldest first."""
        auth(request)
        from .livekit_agent import history
        return {"exchanges": await asyncio.to_thread(history.load)}

    @app.post("/api/livekit/gemini-probe")
    async def livekit_gemini_probe(request: Request):
        """On-demand live 1-token probe of every model in the Gemini free-tier voice pool."""
        auth(request, csrf=True)
        from .livekit_agent import config as lk_config, usage
        try:
            lk_cfg, _, _ = lk_config._build()
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"LiveKit config unreadable: {exc}") from exc
        if not lk_cfg.google_api_key:
            raise HTTPException(status_code=400, detail="google_api_key is not configured.")
        snap = await asyncio.to_thread(usage.probe_pool, lk_cfg.google_api_key, lk_cfg.gemini_pool())
        return {"gemini_today": snap}

    @app.post("/api/livekit/text")
    async def livekit_text(body: TextChatRequest, request: Request):
        """Silent text turn to KB Assistant (same Gemini free-tier pool, tools, and history as voice)."""
        auth(request, csrf=True)
        from .livekit_agent import config as lk_config, text_chat
        try:
            lk_cfg, _, _ = lk_config._build()
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"LiveKit config unreadable: {exc}") from exc
        if not lk_cfg.google_api_key:
            raise HTTPException(status_code=400, detail="google_api_key is not configured in ~/.config/kb-harness/livekit.json.")

        list_fn = getattr(store, "list_sessions", None)
        sessions = await asyncio.to_thread(list_fn, 15) if callable(list_fn) else []
        open_sid = (body.session_id or "").strip()
        cur = next((s for s in sessions if str(s.get("id") or "") == open_sid), None) if open_sid else None
        recent_titles = ", ".join(
            f"{(s.get('title') or 'Untitled')!r}{'[OPEN]' if str(s.get('id') or '') == open_sid else ''}"
            for s in sessions[:10]
        )
        cur_desc = f"{(cur.get('title') or 'Untitled')!r}" if cur else "none (will create new)"
        live_note = (
            f"[LIVE HARNESS STATE] Mode: {'GENERAL (forced Gemini)' if body.general else 'UNIFIED (General off)'}. "
            f"Open chat on screen: {cur_desc}. Recent chats: {recent_titles or 'none'}."
        )

        async def _list_chats() -> str:
            rows = await asyncio.to_thread(list_fn, 15) if callable(list_fn) else []
            lines = [
                f"- {r.get('title') or 'Untitled'} ({'running' if hub.is_running(str(r.get('id') or '')) else 'idle'})"
                for r in rows[:10]
            ]
            return "\n".join(lines) or "No chats yet."

        async def _send_to_chat(message: str, target_chat: str = "") -> str:
            sid = open_sid
            if target_chat and callable(list_fn):
                q = target_chat.strip().lower()
                rows = await asyncio.to_thread(list_fn, 30)
                hit = next((r for r in rows if q in str(r.get("title") or "").lower()), None)
                if hit:
                    sid = str(hit.get("id") or "")
            if not sid:
                created = await asyncio.to_thread(
                    store.create_session,
                    live.launch().get("adapter") or "auto",
                    live.launch().get("model") or "auto",
                    live.launch().get("mode") or "edit",
                    title=" ".join(message.split())[:60] or "New chat",
                )
                sid = str(created.get("id") or "")
            if not sid:
                return "Could not resolve target chat."
            await live._deliver(sid, message, interrupt=True)
            sess = await asyncio.to_thread(store.get_session, sid)
            title = (sess or {}).get("title") or "your chat"
            return f"Sent to {title}."

        async def _recall_kb_and_chats(query: str = "", scope: str = "all") -> str:
            res = await asyncio.to_thread(_recall_for_voice, query, scope, 5)
            return str(res.get("summary") or "No matching history or KB entries found.")

        def _agents(op: str):
            async def call(agent: str = "", message: str = "") -> str:
                if agent_talk is None:
                    return "Agents aren't available here."
                from .livekit_agent.chat_bridge import format_agents_reply  # needs the optional voice packages

                req = {"op": op, "agent": agent, "text": message, "relay": VOICE_RELAY}
                return format_agents_reply(op, await agent_talk.run_command(req))
            return call

        bridge = {
            "list_agents": _agents("list"),
            "read_agent": _agents("show"),
            "message_agent": _agents("tell"),
            "stop_agent": _agents("stop"),
            "list_chats": _list_chats,
            "send_to_chat": _send_to_chat,
            "recall_kb_and_chats": _recall_kb_and_chats,
            "fallback_chat": lambda message="": _send_to_chat(message),
        }
        try:
            out = await text_chat.handle_text_turn(
                lk_cfg,
                body.text,
                general=body.general,
                image_b64=body.image_b64,
                live_note=live_note,
                bridge=bridge,
            )
            if out.get("route") in ("general", "command"):
                try:
                    await asyncio.to_thread(
                        _sync_voice_to_store,
                        out.get("tools_used") or [],
                        str(out.get("id") or ""),
                    )
                except Exception:
                    pass
            return out
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"KB Assistant text turn failed: {exc}") from exc

    @app.get("/api/livekit/wake-templates")
    async def livekit_wake_templates_get(request: Request):
        """Synced on-device wake-word templates (openWakeWord embeddings), shared across devices."""
        auth(request)
        path = Path(cfg.config_dir) / "wake_templates.json"
        if not path.exists():
            return {"templates": {}, "threshold": None}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"templates": {}, "threshold": None}
        templates = data.get("templates") if isinstance(data, dict) and isinstance(data.get("templates"), dict) else {}
        thr = data.get("threshold") if isinstance(data, dict) else None
        if not isinstance(thr, (int, float)) or not (0.01 < float(thr) < 0.3):
            thr = None
        return {"templates": templates, "threshold": thr}

    @app.post("/api/livekit/wake-templates")
    async def livekit_wake_templates_set(body: WakeTemplatesRequest, request: Request):
        """Save wake-word embedding templates to a private 0600 file so Mac + mobile stay in sync."""
        auth(request, csrf=True)
        cleaned: dict[str, Any] = {}
        for k, v in list(body.templates.items())[:32]:
            kk = " ".join(str(k or "").strip().lower().split())[:80]
            if not kk or not isinstance(v, dict):
                continue
            samples = v.get("samples")
            if not isinstance(samples, list) or not samples:
                continue
            cleaned[kk] = {
                "label": str(v.get("label") or kk).strip()[:80],
                "at": int(v.get("at") or 0),
                "spread": float(v.get("spread") or 0.0),
                "samples": samples[:10],
            }
        thr = float(body.threshold) if (body.threshold is not None and 0.01 < float(body.threshold) < 0.3) else None
        payload = json.dumps({"templates": cleaned, "threshold": thr}, separators=(",", ":"))
        if len(payload.encode("utf-8")) > 2_000_000:
            raise HTTPException(status_code=413, detail="Wake templates payload too large.")
        ensure_private_dir(cfg.config_dir)
        path = Path(cfg.config_dir) / "wake_templates.json"
        tmp = path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(payload)
        os.replace(tmp, path)
        return {"ok": True, "count": len(cleaned)}

    @app.delete("/api/livekit/history")
    async def livekit_history_clear(request: Request):
        """Forget the saved voice conversation (the card's Clear; "forget our conversation")."""
        auth(request, csrf=True)
        from .livekit_agent import history
        await asyncio.to_thread(history.clear)
        return {"exchanges": []}

    @app.post("/api/livekit/clientlog")
    async def livekit_clientlog(body: ClientLogRequest, request: Request):
        """The browser's call events (no transcript text, no secrets) for diagnosing a call."""
        auth(request, csrf=True)
        path = live.worker.log_path.parent / "livekit_client.log"
        if path.exists() and path.stat().st_size > 2_000_000:
            path.replace(path.with_suffix(".log.1"))
        now = time.strftime("%Y-%m-%dT%H:%M:%S")
        lines = []
        for ev in body.events[:200]:
            try:
                lines.append(json.dumps({"logged": now, **{str(k)[:40]: v for k, v in ev.items()}})[:2000])
            except (TypeError, ValueError):
                continue
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write("".join(line + "\n" for line in lines))
        return {"ok": True}

    @app.get("/api/settings/launch")
    async def launch_get(request: Request):
        auth(request)
        return {"launch": live.launch()}

    @app.post("/api/settings/launch")
    async def launch_set(body: LaunchRequest, request: Request):
        auth(request, csrf=True)
        if not _ID_RE.match(body.adapter) or (body.model and not _ID_RE.match(body.model)):
            raise HTTPException(status_code=400, detail="Invalid adapter or model id.")
        cfg.data["launch"] = {"adapter": body.adapter, "model": body.model, "mode": body.mode}
        cfg.save()
        return {"launch": live.launch()}

    return live
