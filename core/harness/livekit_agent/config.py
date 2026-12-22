"""Config for the LiveKit voice worker, for both engines.

- local: a LiveKit server on this Mac (started by the harness), Whisper speech-to-text and the
  macOS `say` voice. Needs no accounts; its API key pair is generated on first use.
- cloud: LiveKit Cloud, the maintainer's ElevenLabs voice, and (optionally) Gemini for general
  questions.

Secrets are read only from ~/.config/kb-harness/livekit.json (mode 600) or from
the documented environment overrides. No secret value is ever logged or returned
by config_status().
"""
import json
import os
import secrets
from dataclasses import dataclass
from pathlib import Path

CONFIG_PATH = Path(os.environ.get("KB_HARNESS_CONFIG_DIR") or (Path.home() / ".config" / "kb-harness")) / "livekit.json"
ENGINES = ("local", "cloud")
# This Mac's LiveKit server: signaling on LOCAL_PORT, media on +1 (TCP) and +2 (UDP).
# KB_LIVEKIT_PORT_BASE moves all three (live_check runs a second server beside the real one).
LOCAL_PORT = int(os.environ.get("KB_LIVEKIT_PORT_BASE") or 7880)
LOCAL_URL = f"ws://127.0.0.1:{LOCAL_PORT}"

DEFAULTS = {
    "main_model": "gemini-3.8-flash",
    "cheap_model": "gemini-3.5-flash-lite",
    # Additional distinct free-tier Gemini models tried automatically when main/cheap are
    # exhausted (429 daily quota), rate-limited (RPM), overloaded (503), or timing out.
    "fallback_models": "gemini-3-flash-preview,gemini-3.6-flash,gemini-3.5-flash,gemini-3.1-flash-lite,gemini-3.1-flash-lite-preview",
    # Labels each spoken turn GENERAL or CHAT; must answer in well under a second (measured
    # 2026-12-18: 3.1-flash-lite 0.3-0.5 s, 3.5-flash-lite 3-4 s).
    "route_model": "gemini-3.1-flash-lite",
    "stt_model": "assemblyai/assemblyai-stt-3-7-realtime-agent",
    "tts_model": "eleven_multilingual_v2",
    "room_prefix": "kb-harness-",
    "local_stt_model": "base.en",
}

# Cloud: LiveKit Cloud + ElevenLabs. Local needs only its generated key pair.
REQUIRED = ("livekit_url", "api_key", "api_secret", "eleven_api_key", "voice_id")
LOCAL_REQUIRED = ("local_api_key", "local_api_secret")
# General questions (cloud only) run their own Gemini pipeline and also need a Google key.
GENERAL_REQUIRED = ("google_api_key",)
SECRETS = ("api_key", "api_secret", "eleven_api_key", "google_api_key", "local_api_key", "local_api_secret")
ENV_OVERRIDES = {
    "livekit_url": "LIVEKIT_URL",
    "api_key": "LIVEKIT_API_KEY",
    "api_secret": "LIVEKIT_API_SECRET",
    "eleven_api_key": "ELEVEN_API_KEY",
    "google_api_key": "GOOGLE_API_KEY",
}


class ConfigError(RuntimeError):
    pass


@dataclass
class Config:
    livekit_url: str = ""
    api_key: str = ""
    api_secret: str = ""
    eleven_api_key: str = ""
    voice_id: str = ""
    google_api_key: str = ""
    main_model: str = DEFAULTS["main_model"]
    cheap_model: str = DEFAULTS["cheap_model"]
    fallback_models: str = DEFAULTS["fallback_models"]
    route_model: str = DEFAULTS["route_model"]
    stt_model: str = DEFAULTS["stt_model"]
    tts_model: str = DEFAULTS["tts_model"]
    room_prefix: str = DEFAULTS["room_prefix"]
    local_api_key: str = ""
    local_api_secret: str = ""
    local_stt_model: str = DEFAULTS["local_stt_model"]

    def gemini_pool(self) -> list[str]:
        """Ordered, deduplicated free-tier Gemini models: main -> capable fallbacks -> cheap -> lite fallbacks."""
        extras = [m.strip() for m in (self.fallback_models or "").split(",") if m.strip()]
        capable = [m for m in extras if "lite" not in m.lower()]
        lite = [m for m in extras if "lite" in m.lower()]
        raw = [self.main_model, *capable, self.cheap_model, *lite]
        return list(dict.fromkeys(m for m in raw if m))

    def missing(self, engine: str = "cloud") -> list[str]:
        names = LOCAL_REQUIRED if engine == "local" else REQUIRED
        return [name for name in names if not getattr(self, name)]

    def general_ready(self) -> bool:
        return not self.missing("cloud") and all(getattr(self, n) for n in GENERAL_REQUIRED)

    def server(self, engine: str) -> tuple[str, str, str]:
        """(url, api_key, api_secret) of the LiveKit server for an engine."""
        if engine == "local":
            return LOCAL_URL, self.local_api_key, self.local_api_secret
        return self.livekit_url, self.api_key, self.api_secret


def _read(path: Path) -> dict:
    if not path.exists():
        return {}
    mode = path.stat().st_mode & 0o777
    if mode & 0o077:
        raise ConfigError(f"{path} is mode {mode:o}; chmod 600 {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"cannot read LiveKit config at {path}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"LiveKit config at {path} must be a JSON object")
    return data


def _build(path: Path | str | None = None) -> tuple[Config, Path, list[str]]:
    target = Path(path) if path is not None else CONFIG_PATH
    data = _read(target)
    values = dict(DEFAULTS)
    fields = Config.__dataclass_fields__
    values.update({k: str(v) for k, v in data.items() if k in fields and v is not None})
    for name, env_name in ENV_OVERRIDES.items():
        override = os.environ.get(env_name)
        if override:
            values[name] = override
    cfg = Config(**values)
    return cfg, target, cfg.missing()


def ensure_local_keys(path: Path | str | None = None) -> None:
    """Generate the local LiveKit server's API key pair once and keep it in the private config."""
    target = Path(path) if path is not None else CONFIG_PATH
    data = _read(target)
    if data.get("local_api_key") and data.get("local_api_secret"):
        return
    data["local_api_key"] = "kblocal" + secrets.token_hex(6)
    data["local_api_secret"] = secrets.token_urlsafe(36)
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, target)


def load_config(path: Path | str | None = None, engine: str = "cloud") -> Config:
    cfg, target, _ = _build(path)
    missing = cfg.missing(engine)
    if missing:
        raise ConfigError(
            "LiveKit config incomplete: missing " + ", ".join(missing)
            + f" (set in {target} or via env)"
        )
    return cfg


def config_status(cfg: Config | None = None, path: Path | str | None = None) -> dict:
    if cfg is None:
        cfg, _, _ = _build(path)
    return {
        "configured": not cfg.missing("cloud"),
        "local_configured": not cfg.missing("local"),
        "general_ready": cfg.general_ready(),
        "livekit_url_set": bool(cfg.livekit_url),
        "voice_id_set": bool(cfg.voice_id),
        "secrets_present": {name: bool(getattr(cfg, name)) for name in SECRETS},
        "models": {
            "main": cfg.main_model,
            "cheap": cfg.cheap_model,
            "route": cfg.route_model,
            "stt": cfg.stt_model,
            "tts": cfg.tts_model,
            "local_stt": cfg.local_stt_model,
        },
        "room_prefix": cfg.room_prefix,
    }
