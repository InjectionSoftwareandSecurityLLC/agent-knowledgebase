"""Managed Google Colab GPU (`colab-deepseek`) controller & model registry for the harness.

Lets the maintainer check Google sign-in and Colab access, inspect accurate live
per-model status across every configured Colab setup, start/stop/extend/restart/
reset-tunnel any configured model, and add or remove custom Colab models from
Settings, `kb-tool colab`, Pi's `kb_colab` tool, or KB Assistant voice — with zero LLM tokens.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
import re
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel

DEFAULT_LOCAL_PORT = 11434
ACCESS_CACHE_TTL_S = 20.0

DEFAULT_PROFILES: dict[str, dict[str, Any]] = {
    "free": {
        "id": "free",
        "label": "Free T4 · DeepSeek-V4-Pro 9B",
        "session": "deepseek-free",
        "gpu": "T4",
        "high_mem": False,
        "hf_repo": "mradermacher/DeepSeek-V4-Pro-Qwen3.5-9B-UNCENSORED-heretic-GGUF",
        "hf_file": "DeepSeek-V4-Pro-Qwen3.5-9B-UNCENSORED-heretic.Q8_0.gguf",
        "model": "deepseek-v4-pro-9b-uncensored",
        "ctx_size": 65536,
        "parallel": 2,
        "default_minutes": 720,
        "builtin": True,
    },
    "a100": {
        "id": "a100",
        "label": "A100 High-RAM · DeepSeek-V4-Flash 284B",
        "session": "deepseek",
        "gpu": "A100",
        "high_mem": True,
        "hf_repo": "huihui-ai/Huihui-DeepSeek-V4-Flash-0731-abliterated-GGUF",
        "hf_file": "DeepSeek-V4-Flash-Q4-mxfp4-0731.gguf",
        "model": "deepseek-v4-flash-abliterated",
        "ctx_size": 65536,
        "parallel": 2,
        "default_minutes": 60,
        "builtin": True,
    },
}

# Kept for backwards compatibility with callers/tests importing PROFILES.
PROFILES = DEFAULT_PROFILES

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
_GPU_RE = re.compile(r"^[A-Za-z0-9_-]{1,24}$")

_AUTH_PROMPT_MARKERS = (
    "to authorize colab-cli",
    "enter the authorization code",
    "eoferror",
    "invalid_grant",
    "refresherror",
    "token has been expired or revoked",
    "not logged in",
    "unauthorized",
    "401 ",
    "http 401",
    "credentials were not found",
    "could not automatically determine credentials",
)

_NO_ACCESS_MARKERS = (
    "403",
    "forbidden",
    "not eligible",
    "not available",
    "access denied",
    "permission denied",
    "insufficient permission",
    "accept the terms",
    "terms of service",
    "account is not authorized",
    "colab is not enabled",
    "disabled for your account",
)

_SESSION_RE = re.compile(
    r"^\[(?P<name>[^\]]+)\]\s+(?P<id>\S+)(?:\s*\|\s*(?P<meta>.*))?$"
)


def _iso_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _default_colab_bin() -> Optional[str]:
    found = shutil.which("colab")
    if found:
        return found
    for candidate in (
        Path.home() / ".local" / "bin" / "colab",
        Path("/opt/homebrew/bin/colab"),
        Path("/usr/local/bin/colab"),
    ):
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def _default_script_path() -> Path:
    env_p = os.environ.get("COLAB_DEEPSEEK_SCRIPT", "").strip()
    if env_p:
        return Path(env_p).expanduser()
    return Path.home() / "tools" / "colab-deepseek" / "colab-deepseek"


def _default_state_dir() -> Path:
    env_d = os.environ.get("COLAB_DEEPSEEK_STATE_DIR", "").strip()
    if env_d:
        return Path(env_d).expanduser()
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    base = Path(xdg).expanduser() if xdg else (Path.home() / ".config")
    return base / "colab-deepseek"


async def _default_has_google_token() -> bool:
    """Cross-platform non-interactive check for a stored Google OAuth/ADC token for colab-cli."""
    for env_key in ("KB_COLAB_TOKEN", "COLAB_OAUTH_TOKEN"):
        if os.environ.get(env_key, "").strip():
            return True
    legacy = Path.home() / ".config" / "colab-cli" / "token.json"
    if legacy.is_file() and legacy.stat().st_size > 2:
        return True
    harness_tok = Path(os.environ.get("KB_HARNESS_CONFIG_DIR", Path.home() / ".config" / "kb-harness")) / "colab_token"
    if harness_tok.is_file() and harness_tok.stat().st_size > 2:
        return True
    adc_env = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "").strip()
    if adc_env and Path(adc_env).expanduser().is_file():
        return True
    adc_candidates = [Path.home() / ".config" / "gcloud" / "application_default_credentials.json"]
    if sys.platform == "win32" and os.environ.get("APPDATA"):
        adc_candidates.append(Path(os.environ["APPDATA"]) / "gcloud" / "application_default_credentials.json")
    if any(p.is_file() for p in adc_candidates):
        return True
    if sys.platform == "darwin":
        sec = shutil.which("security") or "/usr/bin/security"
        if Path(sec).is_file():
            try:
                proc = await asyncio.create_subprocess_exec(
                    sec,
                    "find-generic-password",
                    "-s",
                    "google-colab-cli",
                    "-a",
                    "oauth_token",
                    stdin=asyncio.subprocess.DEVNULL,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                )
                rc = await asyncio.wait_for(proc.wait(), timeout=5.0)
                return rc == 0
            except Exception:
                return False
    elif sys.platform.startswith("linux") and shutil.which("secret-tool"):
        try:
            proc = await asyncio.create_subprocess_exec(
                "secret-tool", "lookup", "service", "google-colab-cli", "account", "oauth_token",
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            rc = await asyncio.wait_for(proc.wait(), timeout=5.0)
            return rc == 0
        except Exception:
            return False
    return False


async def _http_get_local(port: int, path: str, timeout: float = 0.8) -> tuple[int, str]:
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection("127.0.0.1", int(port)), timeout=min(0.6, timeout)
        )
        try:
            req = (
                f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{int(port)}\r\n"
                "Connection: close\r\n\r\n"
            ).encode("ascii")
            writer.write(req)
            await writer.drain()
            chunks: list[bytes] = []
            while True:
                chunk = await asyncio.wait_for(reader.read(8192), timeout=timeout)
                if not chunk:
                    break
                chunks.append(chunk)
                if sum(len(c) for c in chunks) > 131072:
                    break
            text = b"".join(chunks).decode("utf-8", errors="replace")
            head, _, body = text.partition("\r\n\r\n")
            first = head.splitlines()[0] if head else ""
            parts = first.split()
            code = int(parts[1]) if len(parts) >= 2 and parts[1].isdigit() else 0
            return code, body
        finally:
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()
    except Exception:
        return 0, ""


async def _default_health_check(port: int) -> bool:
    code, body = await _http_get_local(port, "/health")
    return code == 200 and '"ok"' in body.lower()


async def _default_props_check(port: int) -> dict[str, Any]:
    """Query llama-server `/props` on localhost to identify the live model & context size."""
    code, body = await _http_get_local(port, "/props", timeout=1.0)
    if code != 200 or not body.strip():
        return {}
    try:
        data = json.loads(body)
        if not isinstance(data, dict):
            return {}
        dgs = data.get("default_generation_settings") or {}
        return {
            "model_alias": str(data.get("model_alias") or "").strip(),
            "n_ctx": int(dgs.get("n_ctx")) if isinstance(dgs.get("n_ctx"), int) else None,
            "total_slots": int(data.get("total_slots")) if isinstance(data.get("total_slots"), int) else None,
        }
    except Exception:
        return {}


def _parse_usage(text: str) -> dict[str, Any]:
    out: dict[str, Any] = {
        "balance": None,
        "usage_rate": None,
        "active_assignments": None,
    }
    for raw in text.splitlines():
        line = raw.strip()
        low = line.lower()
        if low.startswith("current balance:"):
            out["balance"] = line.split(":", 1)[1].strip()
        elif low.startswith("usage rate:"):
            out["usage_rate"] = line.split(":", 1)[1].strip()
        elif low.startswith("active assignments:"):
            val = line.split(":", 1)[1].strip()
            try:
                out["active_assignments"] = int(val)
            except ValueError:
                out["active_assignments"] = val
    return out


def _parse_sessions(text: str) -> list[dict[str, str]]:
    sessions: list[dict[str, str]] = []
    for raw in text.splitlines():
        line = raw.strip()
        m = _SESSION_RE.match(line)
        if not m:
            continue
        info: dict[str, str] = {"name": m.group("name").strip(), "id": m.group("id").strip()}
        meta = m.group("meta") or ""
        for part in meta.split("|"):
            if ":" in part:
                k, v = part.split(":", 1)
                info[k.strip().lower()] = v.strip()
        sessions.append(info)
    return sessions


def _clean_tail(text: str, max_chars: int = 260) -> str:
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    if not lines:
        return ""
    joined = " ".join(lines[-2:])
    return joined[-max_chars:]


def _sync_pi_models_json(profile: dict[str, Any], pi_models_path: Optional[Path] = None) -> None:
    """Best-effort sync of a Colab profile into `~/.pi/agent/models.json`."""
    p = pi_models_path or (Path.home() / ".pi" / "agent" / "models.json")
    if not p.is_file():
        return
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        prov = ((data.get("providers") or {}).get("colab-deepseek"))
        if not isinstance(prov, dict):
            return
        models = prov.setdefault("models", [])
        if not isinstance(models, list):
            return
        mid = str(profile["model"])
        entry = {
            "id": mid,
            "name": str(profile.get("label") or mid),
            "reasoning": True,
            "input": ["text"],
            "contextWindow": int(profile.get("ctx_size") or 65536),
            "maxTokens": 8192,
            "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0},
        }
        for i, m in enumerate(models):
            if isinstance(m, dict) and m.get("id") == mid:
                models[i] = {**m, **entry}
                break
        else:
            models.append(entry)
        tmp = p.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        tmp.replace(p)
    except Exception:
        pass


class ColabStartRequest(BaseModel):
    profile: str = "free"
    max_minutes: Optional[int] = None


class ColabStopRequest(BaseModel):
    profile: Optional[str] = None


class ColabExtendRequest(BaseModel):
    minutes: int = 60
    profile: Optional[str] = None


class ColabRestartRequest(BaseModel):
    profile: Optional[str] = None


class ColabTunnelRequest(BaseModel):
    profile: Optional[str] = None


class ColabProfileUpsertRequest(BaseModel):
    id: str
    label: str = ""
    session: str = ""
    gpu: str = "T4"
    high_mem: bool = False
    hf_repo: str
    hf_file: str
    model: str
    ctx_size: int = 65536
    parallel: int = 2
    default_minutes: int = 60
    sync_pi: bool = True


class ColabGpuManager:
    """Supervises Google Colab auth checks, profile registry, and `colab-deepseek` actions."""

    def __init__(
        self,
        cfg: Any = None,
        colab_bin: Optional[str] = None,
        script_path: Optional[Path] = None,
        state_dir: Optional[Path] = None,
        local_port: int = DEFAULT_LOCAL_PORT,
        token_checker: Optional[Callable[[], Any]] = None,
        health_checker: Optional[Callable[[int], Any]] = None,
        props_checker: Optional[Callable[[int], Any]] = None,
        pi_models_path: Optional[Path] = None,
    ) -> None:
        self.cfg = cfg
        self._explicit_colab_bin = colab_bin
        self.script_path = Path(script_path) if script_path else _default_script_path()
        self.state_dir = Path(state_dir) if state_dir else _default_state_dir()
        self.local_port = int(local_port)
        self._token_checker = token_checker or _default_has_google_token
        self._health_checker = health_checker or _default_health_check
        self._props_checker = props_checker or _default_props_check
        self._pi_models_path = pi_models_path

        self._lock = asyncio.Lock()
        self._op_task: Optional[asyncio.Task] = None
        self._op_proc: Optional[asyncio.subprocess.Process] = None
        self._op_kind: str = ""  # "" | "starting" | "stopping" | "restarting" | "reconnecting"
        self._op_profile: str = ""
        self._last_line: str = ""
        self._last_error: str = ""
        self._last_updated: Optional[str] = None

        self._access_cache: Optional[dict[str, Any]] = None
        self._access_cached_at: float = 0.0

    @property
    def profiles_path(self) -> Path:
        return self.state_dir / "profiles.json"

    def load_profiles(self) -> dict[str, dict[str, Any]]:
        """Load built-in + custom Colab profiles from `$STATE_DIR/profiles.json`."""
        merged: dict[str, dict[str, Any]] = {k: dict(v) for k, v in DEFAULT_PROFILES.items()}
        if self.profiles_path.is_file():
            with contextlib.suppress(OSError, ValueError):
                raw = json.loads(self.profiles_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    for pid, val in raw.items():
                        if not isinstance(val, dict) or not _SLUG_RE.match(str(pid)):
                            continue
                        base = merged.get(pid, {})
                        merged[pid] = {
                            "id": pid,
                            "label": str(val.get("label") or base.get("label") or pid),
                            "session": str(val.get("session") or base.get("session") or f"colab-{pid}"),
                            "gpu": str(val.get("gpu") or base.get("gpu") or "T4"),
                            "high_mem": bool(val.get("high_mem", base.get("high_mem", False))),
                            "hf_repo": str(val.get("hf_repo") or base.get("hf_repo") or ""),
                            "hf_file": str(val.get("hf_file") or base.get("hf_file") or ""),
                            "model": str(val.get("model") or base.get("model") or pid),
                            "ctx_size": int(val.get("ctx_size") or base.get("ctx_size") or 65536),
                            "parallel": int(val.get("parallel") or base.get("parallel") or 2),
                            "default_minutes": int(val.get("default_minutes") or base.get("default_minutes") or 60),
                            "builtin": pid in DEFAULT_PROFILES,
                        }
        return merged

    def _save_profiles(self, profiles: dict[str, dict[str, Any]]) -> None:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        with contextlib.suppress(OSError):
            os.chmod(self.state_dir, 0o700)
        tmp = self.profiles_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(profiles, indent=2) + "\n", encoding="utf-8")
        with contextlib.suppress(OSError):
            os.chmod(tmp, 0o600)
        tmp.replace(self.profiles_path)

    def resolve_profile_id(self, query: Optional[str]) -> Optional[str]:
        """Match a profile by id, session name, model alias, GPU name, or display label."""
        profiles = self.load_profiles()
        q = (query or "").strip().lower()
        if not q:
            return None
        if q in profiles:
            return q
        # Exact match on session or model alias
        for pid, p in profiles.items():
            if q in (str(p.get("session", "")).lower(), str(p.get("model", "")).lower()):
                return pid
        # Fuzzy/keyword match (e.g., "t4", "9b", "flash", "a100", custom model name)
        for pid, p in profiles.items():
            hay = f"{pid} {p.get('label', '')} {p.get('gpu', '')} {p.get('model', '')} {p.get('session', '')}".lower()
            if q in hay:
                return pid
        return None

    def upsert_profile(self, req: ColabProfileUpsertRequest) -> dict[str, Any]:
        pid = (req.id or "").strip().lower()
        if not _SLUG_RE.match(pid):
            raise HTTPException(
                status_code=400,
                detail="Profile id must be 1–32 lowercase letters, digits, hyphens, or underscores.",
            )
        gpu = (req.gpu or "T4").strip().upper()
        if not _GPU_RE.match(gpu):
            raise HTTPException(status_code=400, detail="Invalid GPU name.")
        hf_repo = (req.hf_repo or "").strip()
        hf_file = (req.hf_file or "").strip()
        model = (req.model or "").strip()
        if not hf_repo or not hf_file or not model:
            raise HTTPException(status_code=400, detail="hf_repo, hf_file, and model alias are required.")
        ctx_size = int(req.ctx_size)
        if not (4096 <= ctx_size <= 262144):
            raise HTTPException(status_code=400, detail="ctx_size must be between 4096 and 262144.")
        parallel = int(req.parallel)
        if not (1 <= parallel <= 8):
            raise HTTPException(status_code=400, detail="parallel must be between 1 and 8.")
        default_minutes = int(req.default_minutes)
        if not (1 <= default_minutes <= 720):
            raise HTTPException(status_code=400, detail="default_minutes must be between 1 and 720.")
        session = (req.session or "").strip() or (
            DEFAULT_PROFILES[pid]["session"] if pid in DEFAULT_PROFILES else f"colab-{pid}"
        )
        if not _SLUG_RE.match(session.lower()):
            raise HTTPException(status_code=400, detail="Session name must be a simple slug (letters, digits, -/_).")

        profiles = self.load_profiles()
        entry = {
            "id": pid,
            "label": (req.label or "").strip() or f"{gpu} · {model}",
            "session": session,
            "gpu": gpu,
            "high_mem": bool(req.high_mem),
            "hf_repo": hf_repo,
            "hf_file": hf_file,
            "model": model,
            "ctx_size": ctx_size,
            "parallel": parallel,
            "default_minutes": default_minutes,
            "builtin": pid in DEFAULT_PROFILES,
        }
        profiles[pid] = entry
        self._save_profiles(profiles)
        if req.sync_pi:
            _sync_pi_models_json(entry, self._pi_models_path)
        return entry

    def delete_profile(self, profile_id: str) -> dict[str, Any]:
        pid = (profile_id or "").strip().lower()
        if pid in DEFAULT_PROFILES:
            raise HTTPException(status_code=400, detail=f"Built-in profile '{pid}' cannot be deleted.")
        profiles = self.load_profiles()
        if pid not in profiles:
            raise HTTPException(status_code=404, detail=f"Profile '{pid}' not found.")
        removed = profiles.pop(pid)
        self._save_profiles(profiles)
        return removed

    def _resolve_colab_bin(self) -> Optional[str]:
        if self._explicit_colab_bin is not None:
            return self._explicit_colab_bin or None
        return _default_colab_bin()

    def _cmd_env(self) -> dict[str, str]:
        env = os.environ.copy()
        extra = f"{Path.home() / '.local' / 'bin'}:/opt/homebrew/bin:/usr/local/bin"
        env["PATH"] = f"{extra}:{env.get('PATH', '')}"
        env["COLAB_DEEPSEEK_STATE_DIR"] = str(self.state_dir)
        env["COLAB_DEEPSEEK_LOCAL_PORT"] = str(self.local_port)
        return env

    async def _run_cmd(self, args: list[str], timeout: float = 15.0) -> tuple[int, str]:
        try:
            proc = await asyncio.create_subprocess_exec(
                *args,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                env=self._cmd_env(),
            )
            out_b, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
            return int(proc.returncode or 0), (out_b or b"").decode("utf-8", errors="replace")
        except asyncio.TimeoutError:
            with contextlib.suppress(Exception):
                proc.kill()
            return 124, f"Timed out after {int(timeout)}s"
        except FileNotFoundError as exc:
            return 127, str(exc)
        except Exception as exc:
            return 1, str(exc)

    def _read_local_state(self) -> dict[str, Any]:
        profiles = self.load_profiles()
        active_profile = ""
        ap_file = self.state_dir / "active-profile"
        if ap_file.is_file():
            with contextlib.suppress(OSError):
                raw = ap_file.read_text(encoding="utf-8").strip()
                if raw in profiles:
                    active_profile = raw

        tunnel_alive = False
        t_pid_file = self.state_dir / "tunnel.pid"
        if t_pid_file.is_file():
            with contextlib.suppress(OSError, ValueError):
                tunnel_alive = _pid_alive(int(t_pid_file.read_text(encoding="utf-8").strip()))

        tunnel_state = "stopped"
        t_state_file = self.state_dir / "tunnel.state"
        if t_state_file.is_file():
            with contextlib.suppress(OSError):
                parts = t_state_file.read_text(encoding="utf-8").strip().split()
                if parts:
                    tunnel_state = parts[0]
        if not tunnel_alive and tunnel_state in ("connecting", "connected", "reconnecting"):
            tunnel_state = "stopped"

        watchdog_alive = False
        watchdog_remaining_min: Optional[int] = None
        w_pid_file = self.state_dir / "watchdog.pid"
        if w_pid_file.is_file():
            with contextlib.suppress(OSError, ValueError):
                watchdog_alive = _pid_alive(int(w_pid_file.read_text(encoding="utf-8").strip()))
        w_info_file = self.state_dir / "watchdog.info"
        if watchdog_alive and w_info_file.is_file():
            with contextlib.suppress(OSError, ValueError):
                parts = w_info_file.read_text(encoding="utf-8").strip().split()
                if len(parts) >= 2:
                    start_ep = int(parts[0])
                    mins = int(parts[1])
                    rem_s = max(0, (mins * 60) - (int(time.time()) - start_ep))
                    watchdog_remaining_min = rem_s // 60

        return {
            "active_profile": active_profile,
            "tunnel_alive": tunnel_alive,
            "tunnel_state": tunnel_state,
            "watchdog_alive": watchdog_alive,
            "watchdog_remaining_min": watchdog_remaining_min,
        }

    async def check_access(self, refresh: bool = False) -> dict[str, Any]:
        """Verify Colab CLI install, Google account sign-in, and Colab access."""
        now = time.monotonic()
        if not refresh and self._access_cache and (now - self._access_cached_at) < ACCESS_CACHE_TTL_S:
            return dict(self._access_cache)

        colab_bin = self._resolve_colab_bin()
        script_found = self.script_path.is_file() and os.access(self.script_path, os.X_OK)
        base: dict[str, Any] = {
            "installed": bool(colab_bin),
            "script_found": script_found,
            "signed_in": False,
            "colab_access": False,
            "auth_state": "not_installed",
            "auth_message": "",
            "balance": None,
            "usage_rate": None,
            "active_assignments": None,
            "checked_at": _iso_now(),
        }

        if not colab_bin:
            base["auth_message"] = "Colab CLI (`colab`) is not installed on this machine."
            self._access_cache = dict(base)
            self._access_cached_at = now
            return base

        has_token = await self._token_checker()
        if not has_token:
            base["auth_state"] = "signed_out"
            base["auth_message"] = (
                "Not signed into Google for Colab CLI. Run `colab usage` in a terminal to sign in with your Google account."
            )
            self._access_cache = dict(base)
            self._access_cached_at = now
            return base

        rc, out = await self._run_cmd([colab_bin, "usage"], timeout=15.0)
        low = out.lower()

        if any(m in low for m in _AUTH_PROMPT_MARKERS):
            base["signed_in"] = False
            base["colab_access"] = False
            base["auth_state"] = "signed_out"
            base["auth_message"] = (
                "Google sign-in is missing or expired. Run `colab usage` in a terminal to sign in with Google."
            )
        elif rc != 0 and any(m in low for m in _NO_ACCESS_MARKERS):
            base["signed_in"] = True
            base["colab_access"] = False
            base["auth_state"] = "no_access"
            tail = _clean_tail(out)
            base["auth_message"] = (
                f"Signed into Google, but this account does not have Colab access. {tail}".strip()
            )
        elif rc != 0:
            base["signed_in"] = True
            base["colab_access"] = False
            base["auth_state"] = "check_failed"
            tail = _clean_tail(out) or f"colab usage exited with code {rc}"
            base["auth_message"] = f"Could not verify Colab access: {tail}"
        else:
            parsed = _parse_usage(out)
            base.update(parsed)
            base["signed_in"] = True
            base["colab_access"] = True
            base["auth_state"] = "ok"
            base["auth_message"] = "Signed into Google with Colab access."

        self._access_cache = dict(base)
        self._access_cached_at = now
        return base

    def _is_busy(self) -> bool:
        return self._op_task is not None and not self._op_task.done()

    async def status(self, refresh: bool = False) -> dict[str, Any]:
        profiles_map = self.load_profiles()
        access = await self.check_access(refresh=refresh)
        local = self._read_local_state()

        sessions: list[dict[str, str]] = []
        sessions_by_name: dict[str, dict[str, str]] = {}
        colab_bin = self._resolve_colab_bin()
        if access["colab_access"] and colab_bin:
            rc, out = await self._run_cmd([colab_bin, "sessions"], timeout=12.0)
            if rc == 0:
                sessions = _parse_sessions(out)
                for s in sessions:
                    sessions_by_name[s["name"]] = s

        healthy = await self._health_checker(self.local_port)
        props = await self._props_checker(self.local_port) if healthy else {}
        loaded_model = str(props.get("model_alias") or "").strip()
        loaded_n_ctx = props.get("n_ctx")
        loaded_slots = props.get("total_slots")

        busy = self._is_busy()
        operation = self._op_kind if busy else ""

        # Build accurate live status for EVERY configured profile.
        profile_items: list[dict[str, Any]] = []
        active_profiles: list[str] = []
        primary_profile_id: Optional[str] = None
        primary_session: Optional[dict[str, str]] = None

        live_session_count = sum(
            1 for p in profiles_map.values() if p["session"] in sessions_by_name
        )

        for pid, p in profiles_map.items():
            sess_obj = sessions_by_name.get(p["session"])
            sess_live = sess_obj is not None
            if sess_live:
                active_profiles.append(pid)

            model_matches = bool(loaded_model) and loaded_model.lower() == str(p["model"]).lower()
            tunnel_serving = healthy and (
                model_matches
                or (not loaded_model and sess_live and (local["active_profile"] == pid or live_session_count == 1))
            )
            is_op_target = busy and self._op_profile == pid

            if is_op_target:
                p_state = operation
            elif sess_live and tunnel_serving:
                p_state = "running"
            elif sess_live:
                p_state = "loading"
            else:
                p_state = "stopped"

            if primary_profile_id is None and (p_state == "running" or is_op_target):
                primary_profile_id = pid
                primary_session = sess_obj

            p_watchdog = (
                local["watchdog_remaining_min"]
                if (sess_live and (local["active_profile"] == pid or live_session_count == 1))
                else None
            )

            profile_items.append({
                **p,
                "state": p_state,
                "running": sess_live,
                "healthy": tunnel_serving,
                "runtime_id": sess_obj.get("id") if sess_obj else None,
                "live_hardware": (sess_obj.get("hardware") if sess_obj else None) or p["gpu"],
                "live_shape": sess_obj.get("shape") if sess_obj else ("High-RAM" if p["high_mem"] else "Standard"),
                "live_n_ctx": loaded_n_ctx if tunnel_serving else None,
                "live_slots": loaded_slots if tunnel_serving else None,
                "endpoint": f"http://127.0.0.1:{self.local_port}/v1",
                "tunnel_state": local["tunnel_state"] if (sess_live and (local["active_profile"] == pid or live_session_count == 1)) else "stopped",
                "watchdog_remaining_min": p_watchdog,
                "busy": is_op_target,
                "operation": operation if is_op_target else "",
            })

        if primary_profile_id is None and active_profiles:
            primary_profile_id = active_profiles[0]
            primary_session = sessions_by_name.get(profiles_map[primary_profile_id]["session"])

        profile = (
            (self._op_profile if busy and self._op_profile else None)
            or primary_profile_id
            or local["active_profile"]
            or "free"
        )
        pinfo = profiles_map.get(profile) or next(iter(profiles_map.values()))
        running = len(active_profiles) > 0

        if busy:
            state = operation
        elif not access["installed"] or not access["script_found"] or not access["signed_in"] or not access["colab_access"]:
            state = "blocked"
        elif any(item["state"] == "running" for item in profile_items):
            state = "running"
        elif running:
            state = "degraded"
        else:
            state = "stopped"

        return {
            "ok": True,
            "installed": access["installed"],
            "script_found": access["script_found"],
            "signed_in": access["signed_in"],
            "colab_access": access["colab_access"],
            "auth_state": access["auth_state"],
            "auth_message": access["auth_message"],
            "checked_at": access["checked_at"],
            "state": state,
            "running": running,
            "healthy": healthy,
            "profile": profile,
            "active_profiles": active_profiles,
            "profiles": profile_items,
            "session": primary_session["name"] if primary_session else pinfo["session"],
            "hardware": (primary_session.get("hardware") if primary_session else None) or pinfo["gpu"],
            "model": loaded_model or pinfo["model"],
            "loaded_model": loaded_model or None,
            "loaded_n_ctx": loaded_n_ctx,
            "loaded_slots": loaded_slots,
            "endpoint": f"http://127.0.0.1:{self.local_port}/v1",
            "local_port": self.local_port,
            "tunnel_alive": local["tunnel_alive"],
            "tunnel_state": local["tunnel_state"],
            "watchdog_alive": local["watchdog_alive"],
            "watchdog_remaining_min": local["watchdog_remaining_min"],
            "balance": access["balance"],
            "usage_rate": access["usage_rate"],
            "active_assignments": access["active_assignments"],
            "sessions": sessions,
            "busy": busy,
            "operation": operation,
            "last_line": self._last_line,
            "last_error": self._last_error,
            "updated_at": self._last_updated,
        }

    async def _require_ready(self) -> dict[str, Any]:
        access = await self.check_access(refresh=True)
        if not access["installed"]:
            raise HTTPException(status_code=503, detail=access["auth_message"])
        if not access["script_found"]:
            raise HTTPException(
                status_code=500,
                detail=f"Missing colab-deepseek script at {self.script_path}.",
            )
        if not access["signed_in"]:
            raise HTTPException(status_code=412, detail=access["auth_message"])
        if not access["colab_access"]:
            raise HTTPException(status_code=403, detail=access["auth_message"])
        return access

    def _validate_profile(self, profile: Optional[str], *, allow_none: bool = False) -> Optional[str]:
        if not profile:
            return None if allow_none else "free"
        resolved = self.resolve_profile_id(profile)
        if not resolved:
            names = ", ".join(self.load_profiles().keys())
            raise HTTPException(status_code=400, detail=f"Unknown profile '{profile}'. Configured: {names}.")
        return resolved

    async def _terminate_op_proc(self) -> None:
        proc = self._op_proc
        if proc is None or proc.returncode is not None:
            return
        with contextlib.suppress(ProcessLookupError):
            proc.terminate()
        try:
            await asyncio.wait_for(proc.wait(), timeout=3.0)
        except asyncio.TimeoutError:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            with contextlib.suppress(Exception):
                await asyncio.wait_for(proc.wait(), timeout=2.0)

    async def _run_bg_script(self, op_kind: str, profile: str, args: list[str]) -> None:
        self._op_kind = op_kind
        self._op_profile = profile
        self._last_error = ""
        self._last_line = f"{op_kind.capitalize()} Colab GPU ({profile})…"
        self._last_updated = _iso_now()
        tail: list[str] = []
        try:
            proc = await asyncio.create_subprocess_exec(
                str(self.script_path),
                *args,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                env=self._cmd_env(),
            )
            self._op_proc = proc
            assert proc.stdout is not None
            while True:
                raw = await proc.stdout.readline()
                if not raw:
                    break
                line = raw.decode("utf-8", errors="replace").strip()
                if line:
                    self._last_line = line[:240]
                    self._last_updated = _iso_now()
                    tail.append(line)
                    if len(tail) > 12:
                        tail = tail[-12:]
            rc = await proc.wait()
            self._op_proc = None
            self._access_cache = None
            if rc != 0:
                err_tail = " | ".join(tail[-3:]) if tail else f"exit code {rc}"
                self._last_error = f"Colab {op_kind} failed: {err_tail[:300]}"
            else:
                self._last_error = ""
            self._last_updated = _iso_now()
        except asyncio.CancelledError:
            await self._terminate_op_proc()
            self._op_proc = None
            raise
        except Exception as exc:
            self._op_proc = None
            self._last_error = f"Colab {op_kind} error: {exc}"
            self._last_updated = _iso_now()
        finally:
            self._op_kind = ""
            self._op_profile = ""

    async def start(self, profile: str = "free", max_minutes: Optional[int] = None) -> dict[str, Any]:
        prof = self._validate_profile(profile, allow_none=False)
        assert prof is not None
        if max_minutes is not None:
            m = int(max_minutes)
            if not (1 <= m <= 720):
                raise HTTPException(status_code=400, detail="max_minutes must be between 1 and 720.")
        await self._require_ready()
        pinfo = self.load_profiles()[prof]

        async with self._lock:
            if self._is_busy():
                return await self.status(refresh=False)
            args = ["--profile", prof, "up"]
            if max_minutes is not None:
                args.extend(["--max-minutes", str(int(max_minutes))])
            self._op_kind = "starting"
            self._op_profile = prof
            self._last_error = ""
            self._last_line = f"Starting Colab {pinfo['gpu']} ({prof})…"
            self._op_task = asyncio.create_task(self._run_bg_script("starting", prof, args))

        await asyncio.sleep(0.05)
        return await self.status(refresh=False)

    async def stop(self, profile: Optional[str] = None) -> dict[str, Any]:
        prof = self._validate_profile(profile, allow_none=True)
        await self._require_ready()

        async with self._lock:
            if self._is_busy() and self._op_kind == "starting" and self._op_task is not None:
                self._op_task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await self._op_task
                self._op_task = None
            elif self._is_busy() and self._op_kind == "stopping":
                return await self.status(refresh=False)

            target_prof = prof or self._read_local_state().get("active_profile") or "free"
            args = ["--profile", target_prof, "stop"]
            self._op_kind = "stopping"
            self._op_profile = target_prof
            self._last_error = ""
            self._last_line = f"Stopping Colab GPU ({target_prof})…"
            task = asyncio.create_task(self._run_bg_script("stopping", target_prof, args))
            self._op_task = task

        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(asyncio.shield(task), timeout=10.0)
        return await self.status(refresh=True)

    async def extend(self, minutes: int = 60, profile: Optional[str] = None) -> dict[str, Any]:
        m = int(minutes)
        if not (1 <= m <= 720):
            raise HTTPException(status_code=400, detail="minutes must be between 1 and 720.")
        prof = self._validate_profile(profile, allow_none=True)
        await self._require_ready()

        args: list[str] = []
        if prof:
            args.extend(["--profile", prof])
        args.extend(["extend", str(m)])
        rc, out = await self._run_cmd([str(self.script_path), *args], timeout=15.0)
        if rc != 0:
            detail = _clean_tail(out) or "Failed to extend Colab watchdog."
            self._last_error = detail
            raise HTTPException(status_code=409, detail=detail)
        self._last_error = ""
        self._last_line = _clean_tail(out) or f"Auto-stop reset to {m} min."
        self._last_updated = _iso_now()
        return await self.status(refresh=False)

    async def restart(self, profile: Optional[str] = None) -> dict[str, Any]:
        prof = self._validate_profile(profile, allow_none=True)
        await self._require_ready()

        args: list[str] = []
        if prof:
            args.extend(["--profile", prof])
        args.append("restart")
        rc, out = await self._run_cmd([str(self.script_path), *args], timeout=30.0)
        if rc != 0:
            detail = _clean_tail(out) or "Failed to restart llama-server on Colab."
            self._last_error = detail
            raise HTTPException(status_code=500, detail=detail)
        self._last_error = ""
        self._last_line = _clean_tail(out) or "Restarted llama-server on Colab."
        self._last_updated = _iso_now()
        return await self.status(refresh=False)

    async def reset_tunnel(self, profile: Optional[str] = None) -> dict[str, Any]:
        prof = self._validate_profile(profile, allow_none=True)
        await self._require_ready()

        args: list[str] = []
        if prof:
            args.extend(["--profile", prof])
        args.append("reset-tunnel")
        rc, out = await self._run_cmd([str(self.script_path), *args], timeout=70.0)
        if rc != 0:
            detail = _clean_tail(out) or "Failed to reset Colab SSH tunnel."
            self._last_error = detail
            raise HTTPException(status_code=500, detail=detail)
        self._last_error = ""
        self._last_line = _clean_tail(out) or "Reconnected Colab SSH tunnel."
        self._last_updated = _iso_now()
        return await self.status(refresh=False)

    async def shutdown(self) -> None:
        """Cancel any in-flight CLI wrapper task on harness exit without stopping the Colab VM."""
        if self._op_task is not None and not self._op_task.done():
            self._op_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._op_task
        await self._terminate_op_proc()


def register(
    app: FastAPI,
    cfg: Any,
    require_auth: Callable[..., Any],
    manager: Optional[ColabGpuManager] = None,
) -> ColabGpuManager:
    """Attach `/api/system/colab*` endpoints to the harness FastAPI app."""
    mgr = manager or ColabGpuManager(cfg)
    app.state.colab_mgr = mgr

    def _auth(request: Request, check_csrf: bool = False) -> None:
        auth_cfg = cfg.data["auth"] if cfg is not None else {}
        if check_csrf:
            require_auth(request, auth_cfg, check_csrf=True)
        else:
            require_auth(request, auth_cfg)

    @app.get("/api/system/colab")
    async def colab_status(request: Request, refresh: int = 0):
        _auth(request)
        return await mgr.status(refresh=bool(refresh))

    @app.get("/api/system/colab/profiles")
    async def colab_profiles_list(request: Request):
        _auth(request)
        st = await mgr.status(refresh=False)
        return {"ok": True, "profiles": st["profiles"]}

    @app.post("/api/system/colab/profiles")
    async def colab_profiles_upsert(body: ColabProfileUpsertRequest, request: Request):
        _auth(request, check_csrf=True)
        entry = mgr.upsert_profile(body)
        st = await mgr.status(refresh=False)
        return {**st, "saved_profile": entry}

    @app.delete("/api/system/colab/profiles/{profile_id}")
    async def colab_profiles_delete(profile_id: str, request: Request):
        _auth(request, check_csrf=True)
        st_now = await mgr.status(refresh=False)
        if profile_id.strip().lower() in (st_now.get("active_profiles") or []):
            raise HTTPException(status_code=409, detail="Stop this profile's Colab session before deleting it.")
        removed = mgr.delete_profile(profile_id)
        st = await mgr.status(refresh=False)
        return {**st, "deleted_profile": removed}

    @app.post("/api/system/colab/start")
    async def colab_start(body: ColabStartRequest, request: Request):
        _auth(request, check_csrf=True)
        return await mgr.start(profile=body.profile, max_minutes=body.max_minutes)

    @app.post("/api/system/colab/stop")
    async def colab_stop(body: ColabStopRequest, request: Request):
        _auth(request, check_csrf=True)
        return await mgr.stop(profile=body.profile)

    @app.post("/api/system/colab/extend")
    async def colab_extend(body: ColabExtendRequest, request: Request):
        _auth(request, check_csrf=True)
        return await mgr.extend(minutes=body.minutes, profile=body.profile)

    @app.post("/api/system/colab/restart")
    async def colab_restart(body: ColabRestartRequest, request: Request):
        _auth(request, check_csrf=True)
        return await mgr.restart(profile=body.profile)

    @app.post("/api/system/colab/tunnel")
    async def colab_reset_tunnel(body: ColabTunnelRequest, request: Request):
        _auth(request, check_csrf=True)
        return await mgr.reset_tunnel(profile=body.profile)

    return mgr
