"""Private, local zero-shot voice cloning for KB Assistant (macOS MLX + Linux/Windows PyTorch).

Supports local engines across platforms:
  - Apple Silicon macOS (MLX): `chatterbox` Turbo 4-bit, `qwen3` TTS 0.6B Base 4-bit (`mlx-audio`),
    and classic `f5` (`f5-tts-mlx`).
  - Linux / Windows / Intel macOS (PyTorch CUDA/MPS/CPU): `chatterbox_torch` (`chatterbox-tts`),
    `f5_torch` (`f5-tts`), and `pocket` (Kyutai `pocket-tts`, CPU-first).

No custom voice audio is ever stored in the repository. Each user's clips live only in
~/.config/kb-harness/custom_voice/ (mode 0700/0600, override via KB_CUSTOM_VOICE_DIR):
  - active.json              ({"active_id": "<slug>", "engine": "chatterbox"})
  - voices/<id>/ref.wav      (24 kHz mono 16-bit WAV, 4-15 s of clean speech)
  - voices/<id>/ref.txt      (transcript of ref.wav; auto-transcribed with faster-whisper on upload)
  - voices/<id>/meta.json    (id, name, source_filename, duration_s, sample_rate, transcript)

Legacy single-voice layouts (top-level ref.wav/ref.txt/meta.json) are migrated automatically.
Requires one installed local TTS backend (`mlx-audio`, `f5-tts-mlx`, `chatterbox-tts`, `f5-tts`,
or `pocket-tts`) and `ffmpeg` on PATH.
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
import gc
import hashlib
import io
import json
import logging
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path
from typing import AsyncIterator, Iterator

try:
    import numpy as np
except ImportError:  # Optional voice dependency; server boots without it.
    np = None  # type: ignore[assignment]


def _ensure_numpy():
    """Import numpy lazily if it was installed after server boot."""
    global np
    if np is None:
        try:
            import importlib
            importlib.invalidate_caches()
            import numpy as _np
            np = _np
        except ImportError:
            return None
    return np

logger = logging.getLogger("kb-harness.custom_voice")

SAMPLE_RATE = 24000
MAX_UPLOAD_BYTES = 25 * 1024 * 1024
DEFAULT_MAX_REF_SECONDS = 12.0
DEFAULT_STEPS = 8
MAX_CACHE_ENTRIES = 24
AUTO_CACHE_MAX_CHARS = 120
MODEL_NAME = "lucasnewman/f5-tts-mlx"
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")

ENGINES: dict[str, dict[str, str]] = {
    "chatterbox": {
        "id": "chatterbox",
        "label": "Chatterbox Turbo (MLX, fast streaming)",
        "model": "mlx-community/chatterbox-turbo-4bit",
        "pkg": "mlx_audio",
        "pip": "mlx-audio",
        "backend": "mlx",
    },
    "qwen3": {
        "id": "qwen3",
        "label": "Qwen3-TTS 0.6B (MLX, LLM prosody)",
        "model": "mlx-community/Qwen3-TTS-12Hz-0.6B-Base-4bit",
        "pkg": "mlx_audio",
        "pip": "mlx-audio",
        "backend": "mlx",
    },
    "f5": {
        "id": "f5",
        "label": "F5-TTS (MLX, classic)",
        "model": MODEL_NAME,
        "pkg": "f5_tts_mlx",
        "pip": "f5-tts-mlx",
        "backend": "mlx",
    },
    "chatterbox_torch": {
        "id": "chatterbox_torch",
        "label": "Chatterbox Turbo (PyTorch GPU/CPU)",
        "model": "ResembleAI/chatterbox-turbo",
        "pkg": "chatterbox",
        "pip": "chatterbox-tts",
        "backend": "torch",
    },
    "f5_torch": {
        "id": "f5_torch",
        "label": "F5-TTS (PyTorch GPU/CPU)",
        "model": "SWivid/F5-TTS",
        "pkg": "f5_tts",
        "pip": "f5-tts",
        "backend": "torch",
    },
    "pocket": {
        "id": "pocket",
        "label": "Kyutai Pocket TTS (CPU fast)",
        "model": "kyutai/pocket-tts",
        "pkg": "pocket_tts",
        "pip": "pocket-tts",
        "backend": "torch",
    },
}
ENGINE_ORDER = ("chatterbox", "qwen3", "f5", "chatterbox_torch", "f5_torch", "pocket")
MLX_ENGINES = ("chatterbox", "qwen3", "f5")
PORTABLE_ENGINES = ("chatterbox_torch", "f5_torch", "pocket")

_LOCK = threading.Lock()
# MLX binds Stream(gpu, 0) per OS thread: pin ALL synthesis work to one dedicated worker thread so
# MLX reuses the same GPU stream and PyTorch models stay serialized cleanly.
_MLX_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="kb-tts")
_MODEL = None  # F5 MLX model (kept for backwards compatibility)
_LOADED_ENGINE: str = ""
_LOADED_MODEL = None
_CHATTERBOX_COND_KEY: tuple[str, float] | None = None  # (voice_id, ref_mtime)
_POCKET_STATE_CACHE: dict[str, tuple[float, object]] = {}  # voice_id -> (mtime, voice_state)
_REF_CACHE: dict[str, tuple[float, object, str]] = {}  # voice_id -> (mtime, mx_audio, transcript)
_VERIFIED_ENGINES: set[str] = set()
_COMPAT_APPLIED = False
_PREP_LOCK = threading.Lock()
_PREP_STATE: dict[str, object] = {
    "state": "idle",       # "idle" | "preparing" | "ready" | "error"
    "engine": "",
    "voice_id": "",
    "stage": "",
    "error": "",
    "started_at": 0.0,
}


class _NoopWatermarker:
    """Fallback when resemble-perth's optional binary watermarker isn't available (e.g. Linux arm64)."""
    def apply_watermark(self, wav, sample_rate=None):
        return wav


def _patch_chatterbox_watermarker() -> None:
    try:
        import perth
        if getattr(perth, "PerthImplicitWatermarker", None) is None:
            perth.PerthImplicitWatermarker = getattr(perth, "DummyWatermarker", None) or _NoopWatermarker
    except Exception:
        pass


def is_apple_silicon() -> bool:
    return sys.platform == "darwin" and platform.machine().lower() in ("arm64", "aarch64")


def recommended_install_pkg() -> str:
    return "mlx-audio" if is_apple_silicon() else "chatterbox-tts"


def _torch_device() -> str:
    try:
        import torch
        if torch.cuda.is_available():
            return "cuda"
        if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            return "mps"
    except Exception:
        pass
    return "cpu"


def _backend_label(engine_id: str) -> str:
    spec = ENGINES.get(engine_id) or {}
    if spec.get("backend") == "mlx":
        return "Apple Silicon MLX"
    if engine_id == "pocket":
        return "Local CPU (Pocket TTS)"
    dev = _torch_device().upper()
    return f"PyTorch ({dev})"


def voice_dir() -> Path:
    env = os.environ.get("KB_CUSTOM_VOICE_DIR")
    if env:
        return Path(env)
    return Path.home() / ".config" / "kb-harness" / "custom_voice"


def _voices_root() -> Path:
    return voice_dir() / "voices"


def _active_path() -> Path:
    return voice_dir() / "active.json"


def _slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (name or "").strip().lower()).strip("-")
    return (s or "voice")[:40]


def _migrate_legacy_if_needed() -> None:
    """Move a legacy single-voice ref.wav/ref.txt into voices/<slug>/ without losing it."""
    d = voice_dir()
    legacy_wav = d / "ref.wav"
    legacy_txt = d / "ref.txt"
    if not (legacy_wav.is_file() and legacy_txt.is_file()):
        return
    root = _voices_root()
    if root.is_dir() and any(p.is_dir() for p in root.iterdir()):
        return
    meta: dict = {}
    legacy_meta = d / "meta.json"
    if legacy_meta.is_file():
        try:
            meta = json.loads(legacy_meta.read_text(encoding="utf-8"))
        except Exception:
            meta = {}
    name = str(meta.get("name") or "Custom voice").strip() or "Custom voice"
    vid = _slugify(name)
    vdir = root / vid
    vdir.mkdir(mode=0o700, parents=True, exist_ok=True)
    shutil.move(str(legacy_wav), str(vdir / "ref.wav"))
    shutil.move(str(legacy_txt), str(vdir / "ref.txt"))
    meta["id"] = vid
    meta["name"] = name
    (vdir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    os.chmod(vdir / "meta.json", 0o600)
    if legacy_meta.is_file():
        try:
            legacy_meta.unlink()
        except OSError:
            pass
    _write_active_id(vid)


def _read_state() -> dict:
    p = _active_path()
    if not p.is_file():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_state(updates: dict) -> None:
    d = voice_dir()
    d.mkdir(mode=0o700, parents=True, exist_ok=True)
    cur = _read_state()
    cur.update(updates)
    p = _active_path()
    p.write_text(json.dumps(cur, indent=2), encoding="utf-8")
    os.chmod(p, 0o600)


def _read_active_id() -> str:
    vid = str(_read_state().get("active_id") or "").strip()
    return vid if _ID_RE.match(vid) else ""


def _write_active_id(vid: str) -> None:
    _write_state({"active_id": vid})


def _read_engine_id() -> str:
    eng = str(_read_state().get("engine") or "").strip().lower()
    return eng if eng in ENGINES else ""


def _write_engine_id(eng: str) -> None:
    _write_state({"engine": eng})


def engine_installed(engine_id: str) -> bool:
    import importlib
    importlib.invalidate_caches()
    spec = ENGINES.get((engine_id or "").strip().lower())
    if not spec:
        return False
    pkg = spec["pkg"]
    try:
        if spec.get("backend") == "mlx":
            import mlx.core  # noqa: F401
            if pkg == "mlx_audio":
                import mlx_audio.tts.utils  # noqa: F401
                return True
            if pkg == "f5_tts_mlx":
                import f5_tts_mlx  # noqa: F401
                return True
            return False
        if pkg == "chatterbox":
            import torch  # noqa: F401
            try:
                import chatterbox.tts_turbo  # noqa: F401
                return True
            except Exception:
                import chatterbox.tts  # noqa: F401
                return True
        if pkg == "f5_tts":
            import torch  # noqa: F401
            import f5_tts.api  # noqa: F401
            return True
        if pkg == "pocket_tts":
            import pocket_tts  # noqa: F401
            return True
    except Exception:
        return False
    return False


def diagnose_install(engine_id: str | None = None) -> str | None:
    """Return a clear diagnostic string if the recommended local voice engine fails to import, else None."""
    eid = (engine_id or "").strip().lower() or ("chatterbox" if is_apple_silicon() else "chatterbox_torch")
    spec = ENGINES.get(eid)
    if not spec:
        return f"Unknown voice engine {eid!r}."
    pkg = spec["pkg"]
    try:
        if spec.get("backend") == "mlx":
            import mlx.core  # noqa: F401
            if pkg == "mlx_audio":
                import mlx_audio.tts.utils  # noqa: F401
            elif pkg == "f5_tts_mlx":
                import f5_tts_mlx  # noqa: F401
        elif pkg == "chatterbox":
            import torch  # noqa: F401
            try:
                import chatterbox.tts_turbo  # noqa: F401
            except Exception:
                import chatterbox.tts  # noqa: F401
        elif pkg == "f5_tts":
            import torch  # noqa: F401
            import f5_tts.api  # noqa: F401
        elif pkg == "pocket_tts":
            import pocket_tts  # noqa: F401
        return None
    except Exception as exc:
        msg = f"{type(exc).__name__}: {exc}"
        if "libgomp" in msg or "libsndfile" in msg:
            return f"{spec['pip']} installed, but a Linux system library is missing ({msg}). Install `libgomp1 libsndfile1 ffmpeg` (e.g. `apt-get install -y libgomp1 libsndfile1 ffmpeg`) and restart."
        return f"{spec['pip']} failed to import ({msg})."


def available_engines() -> list[dict]:
    out: list[dict] = []
    apple = is_apple_silicon()
    order = ENGINE_ORDER if apple else PORTABLE_ENGINES
    for eid in order:
        spec = ENGINES[eid]
        inst = engine_installed(eid)
        if apple and spec.get("backend") != "mlx" and not inst:
            continue
        out.append({
            "id": spec["id"],
            "label": spec["label"],
            "model": spec["model"],
            "pip": spec.get("pip", spec["pkg"].replace("_", "-")),
            "backend": spec.get("backend", "torch"),
            "installed": inst,
        })
    return out


def active_engine(requested: str | None = None) -> str:
    req = (requested or "").strip().lower()
    if req in ENGINES and engine_installed(req):
        return req
    saved = _read_engine_id()
    if saved and engine_installed(saved):
        return saved
    for eid in ENGINE_ORDER:
        if engine_installed(eid):
            return eid
    return "f5" if is_apple_silicon() else "chatterbox_torch"


def set_engine(engine_id: str) -> dict:
    eid = (engine_id or "").strip().lower()
    if eid not in ENGINES:
        raise ValueError(f"Unknown voice engine {eid!r}.")
    if not engine_installed(eid):
        pkg = ENGINES[eid].get("pip") or ENGINES[eid]["pkg"].replace("_", "-")
        raise ValueError(f"Engine {eid!r} requires `{pkg}` in .venv.")
    _write_engine_id(eid)
    return status()


def _list_voices_unlocked() -> list[dict]:
    _migrate_legacy_if_needed()
    root = _voices_root()
    if not root.is_dir():
        return []
    out: list[dict] = []
    for sub in sorted(root.iterdir()):
        if not sub.is_dir() or not _ID_RE.match(sub.name):
            continue
        if not ((sub / "ref.wav").is_file() and (sub / "ref.txt").is_file()):
            continue
        meta: dict = {}
        mp = sub / "meta.json"
        if mp.is_file():
            try:
                meta = json.loads(mp.read_text(encoding="utf-8"))
            except Exception:
                meta = {}
        out.append({
            "id": sub.name,
            "name": str(meta.get("name") or sub.name),
            "duration_s": float(meta.get("duration_s") or 0.0),
            "transcript": str(meta.get("transcript") or ""),
        })
    return out


def list_voices() -> list[dict]:
    return _list_voices_unlocked()


def active_voice_id(requested: str | None = None) -> str:
    voices = _list_voices_unlocked()
    ids = {v["id"] for v in voices}
    if requested and requested in ids:
        return requested
    cur = _read_active_id()
    if cur in ids:
        return cur
    return voices[0]["id"] if voices else ""


def is_available(engine: str | None = None) -> bool:
    if _ensure_numpy() is None:
        return False
    if engine:
        return engine_installed(engine)
    return any(engine_installed(eid) for eid in ENGINE_ORDER)


def is_configured() -> bool:
    return bool(_list_voices_unlocked())


def is_model_ready(engine: str | None = None) -> bool:
    eng = active_engine(engine)
    return bool(eng and ((_LOADED_ENGINE == eng and _LOADED_MODEL is not None) or eng in _VERIFIED_ENGINES))


def unload_model(*, keep_ready: bool = True) -> None:
    """Release the resident local TTS model from this process's RAM (e.g. before the LiveKit worker loads it)."""
    global _MODEL, _LOADED_ENGINE, _LOADED_MODEL, _CHATTERBOX_COND_KEY
    with _LOCK:
        if _LOADED_ENGINE and keep_ready and _LOADED_MODEL is not None:
            _VERIFIED_ENGINES.add(_LOADED_ENGINE)
        _LOADED_MODEL = None
        _MODEL = None
        _CHATTERBOX_COND_KEY = None
        _POCKET_STATE_CACHE.clear()
        _LOADED_ENGINE = ""
        gc.collect()
        try:
            import mlx.core as mx
            mx.clear_cache()
        except Exception:
            pass
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            pass


def start_prepare(engine: str | None = None, voice_id: str | None = None) -> dict:
    """Kick off background model download/load + voice conditioning so the UI can show live progress."""
    if not (is_available() and is_configured()):
        return status()
    eng = active_engine(engine)
    vid = active_voice_id(voice_id)
    with _PREP_LOCK:
        if is_model_ready(eng):
            _PREP_STATE.update({
                "state": "ready", "engine": eng, "voice_id": vid,
                "stage": "Ready", "error": "", "started_at": 0.0,
            })
            return status()
        if _PREP_STATE.get("state") == "preparing" and _PREP_STATE.get("engine") == eng:
            return status()
        _PREP_STATE.update({
            "state": "preparing",
            "engine": eng,
            "voice_id": vid,
            "stage": f"Downloading & loading {ENGINES.get(eng, {}).get('label', eng)}…",
            "error": "",
            "started_at": time.time(),
        })

    def _run() -> None:
        try:
            _preload_locked(eng)
            _VERIFIED_ENGINES.add(eng)
            with _PREP_LOCK:
                _PREP_STATE.update({
                    "state": "ready", "engine": eng, "voice_id": vid,
                    "stage": "Ready", "error": "", "started_at": 0.0,
                })
        except Exception as exc:
            logger.warning("custom voice prepare failed (%s): %s", eng, exc)
            with _PREP_LOCK:
                _PREP_STATE.update({
                    "state": "error", "engine": eng, "voice_id": vid,
                    "stage": "", "error": f"{type(exc).__name__}: {exc}", "started_at": 0.0,
                })

    _MLX_EXECUTOR.submit(_run)
    return status()


def status() -> dict:
    engines = available_engines()
    installed = any(e["installed"] for e in engines)
    voices = _list_voices_unlocked()
    configured = bool(voices)
    act_id = active_voice_id()
    act = next((v for v in voices if v["id"] == act_id), None)
    eng = active_engine() if installed else ""
    rec_pkg = recommended_install_pkg()
    m_ready = bool(installed and configured and is_model_ready(eng))
    with _PREP_LOCK:
        p_state = str(_PREP_STATE.get("state") or "idle")
        p_eng = str(_PREP_STATE.get("engine") or "")
        p_stage = str(_PREP_STATE.get("stage") or "")
        p_err = str(_PREP_STATE.get("error") or "")
        p_started = float(_PREP_STATE.get("started_at") or 0.0)
    if m_ready:
        p_state, p_stage, p_err, p_elapsed = "ready", "Ready", "", 0.0
    elif p_eng and p_eng != eng and p_state != "preparing":
        p_state, p_stage, p_err, p_elapsed = "idle", "", "", 0.0
    else:
        p_elapsed = round(max(0.0, time.time() - p_started), 1) if (p_state == "preparing" and p_started > 0) else 0.0
    return {
        "installed": installed,
        "platform_supported": True,
        "install_pkg": rec_pkg,
        "install_label": f"Install Local Voice Cloning ({rec_pkg})",
        "backend_label": _backend_label(eng) if eng else ("Apple Silicon MLX" if is_apple_silicon() else "PyTorch (GPU/CPU)"),
        "configured": configured,
        "model_ready": m_ready,
        "prep_state": p_state,
        "prep_stage": p_stage,
        "prep_error": p_err,
        "prep_elapsed_s": p_elapsed,
        "ready": installed and configured and m_ready,
        "active_id": act_id,
        "name": act["name"] if act else "",
        "duration_s": act["duration_s"] if act else 0.0,
        "transcript": act["transcript"] if act else "",
        "voices": voices,
        "engine": eng,
        "engines": engines,
    }


def select_voice(voice_id: str) -> dict:
    vid = (voice_id or "").strip()
    voices = _list_voices_unlocked()
    if not any(v["id"] == vid for v in voices):
        raise ValueError(f"Custom voice {vid!r} not found.")
    _write_active_id(vid)
    return status()


def rename_voice(voice_id: str, name: str) -> dict:
    """Change a voice's display name (its id/folder stays the same)."""
    _migrate_legacy_if_needed()
    vid = (voice_id or "").strip()
    clean = " ".join((name or "").split())[:60]
    if not clean:
        raise ValueError("Voice name cannot be empty.")
    if not _ID_RE.match(vid) or not (_voices_root() / vid / "ref.wav").is_file():
        raise ValueError(f"Custom voice {vid!r} not found.")
    mp = _voices_root() / vid / "meta.json"
    meta: dict = {}
    if mp.is_file():
        try:
            meta = json.loads(mp.read_text(encoding="utf-8"))
        except Exception:
            meta = {}
    meta["id"] = vid
    meta["name"] = clean
    mp.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    os.chmod(mp, 0o600)
    return status()


def _transcribe_wav_16k(wav_24k_path: Path) -> str:
    """Auto-transcribe the reference WAV with faster-whisper (numpy input, never PyAV)."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return ""
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
        tmp = tf.name
    try:
        subprocess.run(
            [ffmpeg, "-y", "-i", str(wav_24k_path), "-ac", "1", "-ar", "16000", "-sample_fmt", "s16", tmp],
            check=True, capture_output=True, timeout=30,
        )
        with wave.open(tmp, "rb") as w:
            audio = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        from faster_whisper import WhisperModel
        model = WhisperModel("base.en", device="cpu", compute_type="int8")
        segs, _ = model.transcribe(audio, beam_size=5, language="en")
        return " ".join(s.text.strip() for s in segs).strip()
    except Exception as exc:
        logger.warning("custom voice auto-transcribe failed: %s", exc)
        return ""
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def _wav_duration_s(path: Path) -> float:
    with wave.open(str(path), "rb") as w:
        rate = w.getframerate() or SAMPLE_RATE
        return round(w.getnframes() / rate, 2)


def _unique_voice_id(base: str) -> str:
    root = _voices_root()
    slug = _slugify(base)
    if not (root / slug).exists():
        return slug
    for i in range(2, 1000):
        cand = f"{slug[:36]}-{i}"
        if not (root / cand).exists():
            return cand
    raise RuntimeError("Too many custom voices with the same name.")


def install_sample(
    audio_bytes: bytes,
    filename: str = "sample.wav",
    *,
    name: str = "",
    transcript: str = "",
    start_s: float | None = None,
    max_s: float = DEFAULT_MAX_REF_SECONDS,
    make_active: bool = True,
) -> dict:
    """Add a new custom voice from an uploaded audio clip without overwriting existing voices."""
    if not audio_bytes:
        raise ValueError("Audio file is empty.")
    if len(audio_bytes) > MAX_UPLOAD_BYTES:
        raise ValueError("Audio file is too large (max 25 MB).")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is required on PATH to convert custom voice samples.")

    _migrate_legacy_if_needed()
    root = _voices_root()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        os.chmod(voice_dir(), 0o700)
        os.chmod(root, 0o700)
    except OSError:
        pass

    clean_name = " ".join((name or "").split())[:60] or Path(filename or "Custom voice").stem.replace("_", " ").replace("-", " ").strip()[:60] or "Custom voice"
    vid = _unique_voice_id(clean_name)
    vdir = root / vid

    ext = Path(filename or "sample.wav").suffix.lower() or ".wav"
    if len(ext) > 10 or not ext.startswith("."):
        ext = ".wav"
    with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tf_in:
        tf_in.write(audio_bytes)
        in_path = tf_in.name
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf_out:
        tmp_wav = Path(tf_out.name)
    try:
        cmd = [ffmpeg, "-y"]
        if start_s is not None and start_s > 0:
            cmd += ["-ss", f"{float(start_s):.2f}"]
        cmd += ["-i", in_path, "-t", f"{max(3.0, min(float(max_s), 15.0)):.2f}",
                "-ac", "1", "-ar", str(SAMPLE_RATE), "-sample_fmt", "s16", str(tmp_wav)]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
        if res.returncode != 0 or not tmp_wav.is_file():
            raise ValueError("Could not decode audio file. Upload a valid MP3, WAV, M4A, or OGG clip.")
        dur = _wav_duration_s(tmp_wav)
        if dur < 1.5:
            raise ValueError("Audio clip is too short (need at least 2 seconds of clear speech).")

        clean_tx = " ".join((transcript or "").split()).strip()
        if not clean_tx:
            clean_tx = _transcribe_wav_16k(tmp_wav)
        if not clean_tx:
            raise ValueError("Could not transcribe speech in the clip; provide a clearer clip or enter the transcript.")

        vdir.mkdir(mode=0o700, parents=True, exist_ok=True)
        ref_wav = vdir / "ref.wav"
        ref_txt = vdir / "ref.txt"
        meta_path = vdir / "meta.json"
        shutil.move(str(tmp_wav), str(ref_wav))
        os.chmod(ref_wav, 0o600)

        ref_txt.write_text(clean_tx, encoding="utf-8")
        os.chmod(ref_txt, 0o600)

        meta = {
            "id": vid,
            "name": clean_name,
            "source_filename": Path(filename or "sample").name[:80],
            "duration_s": dur,
            "sample_rate": SAMPLE_RATE,
            "transcript": clean_tx,
        }
        meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        os.chmod(meta_path, 0o600)
        if make_active or not _read_active_id():
            _write_active_id(vid)
        st = status()
        st["added_id"] = vid
        return st
    finally:
        for p in (in_path, str(tmp_wav)):
            try:
                if os.path.exists(p):
                    os.unlink(p)
            except OSError:
                pass


def delete_sample(voice_id: str | None = None) -> dict:
    """Delete one custom voice (by id, or the active one if omitted) without touching others."""
    _migrate_legacy_if_needed()
    vid = (voice_id or "").strip() or active_voice_id()
    with _LOCK:
        if vid and _ID_RE.match(vid):
            _REF_CACHE.pop(vid, None)
            _POCKET_STATE_CACHE.pop(vid, None)
            vdir = _voices_root() / vid
            if vdir.is_dir():
                shutil.rmtree(vdir, ignore_errors=True)
        remaining = _list_voices_unlocked()
        if _read_active_id() == vid or _read_active_id() not in {v["id"] for v in remaining}:
            _write_active_id(remaining[0]["id"] if remaining else "")
    return status()


def _apply_mlx_compat() -> None:
    """mlx >= 0.33 requires Python ints in mx.random.normal(shape); f5-tts-mlx 0.2.6 passes 0-d mx.array."""
    global _COMPAT_APPLIED
    if _COMPAT_APPLIED:
        return
    import mlx.core as mx
    orig = mx.random.normal

    def _compat_normal(shape=(), *args, **kwargs):
        if isinstance(shape, (tuple, list)):
            shape = tuple(int(x.item()) if isinstance(x, mx.array) else int(x) for x in shape)
        return orig(shape, *args, **kwargs)

    mx.random.normal = _compat_normal
    _COMPAT_APPLIED = True


def _resolve_ref_files(voice_id: str | None = None) -> tuple[str, Path, Path, float]:
    vid = active_voice_id(voice_id)
    if not vid:
        raise FileNotFoundError("No custom voice reference sample is configured.")
    vdir = _voices_root() / vid
    ref_wav = vdir / "ref.wav"
    ref_txt = vdir / "ref.txt"
    if not ref_wav.is_file() or not ref_txt.is_file():
        raise FileNotFoundError(f"Custom voice {vid!r} is missing its audio or transcript.")
    return vid, ref_wav, ref_txt, ref_wav.stat().st_mtime


def _unload_other_engine(want: str) -> None:
    """Keep at most one local TTS model resident in memory."""
    global _MODEL, _LOADED_ENGINE, _LOADED_MODEL, _CHATTERBOX_COND_KEY
    if _LOADED_ENGINE and _LOADED_ENGINE != want:
        _LOADED_MODEL = None
        _MODEL = None
        _CHATTERBOX_COND_KEY = None
        _POCKET_STATE_CACHE.clear()
        _LOADED_ENGINE = ""
        try:
            import mlx.core as mx
            mx.clear_cache()
        except Exception:
            pass
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:
            pass


def _load_model_and_ref(voice_id: str | None = None):
    """Load the F5-TTS model + reference clip (must run under _LOCK on _MLX_EXECUTOR)."""
    global _MODEL, _LOADED_ENGINE, _LOADED_MODEL
    import mlx.core as mx
    import soundfile as sf
    from f5_tts_mlx.cfm import F5TTS
    from f5_tts_mlx.generate import TARGET_RMS

    _apply_mlx_compat()
    _unload_other_engine("f5")
    vid, ref_wav, ref_txt, mtime = _resolve_ref_files(voice_id)
    if _MODEL is None:
        _MODEL = F5TTS.from_pretrained(MODEL_NAME, quantization_bits=8)
        _LOADED_ENGINE = "f5"
        _LOADED_MODEL = _MODEL
    cached = _REF_CACHE.get(vid)
    if cached is None or cached[0] != mtime:
        audio, sr = sf.read(str(ref_wav))
        if sr != SAMPLE_RATE:
            raise ValueError(f"Reference audio must be {SAMPLE_RATE} Hz, got {sr} Hz.")
        arr = mx.array(audio)
        rms = mx.sqrt(mx.mean(mx.square(arr)))
        if float(rms.item()) < TARGET_RMS:
            arr = arr * TARGET_RMS / rms
        tx = ref_txt.read_text(encoding="utf-8").strip()
        cached = (mtime, arr, tx)
        _REF_CACHE[vid] = cached
    return _MODEL, cached[1], cached[2]


def _load_mlx_audio_model(engine: str):
    """Load an mlx-audio TTS model (`chatterbox` or `qwen3`) on _MLX_EXECUTOR."""
    global _LOADED_ENGINE, _LOADED_MODEL, _CHATTERBOX_COND_KEY
    _unload_other_engine(engine)
    if _LOADED_ENGINE == engine and _LOADED_MODEL is not None:
        return _LOADED_MODEL
    from mlx_audio.tts.utils import load_model

    model_id = ENGINES[engine]["model"]
    logger.info("Loading local voice engine %s (%s)", engine, model_id)
    model = load_model(model_id)
    _LOADED_ENGINE = engine
    _LOADED_MODEL = model
    _CHATTERBOX_COND_KEY = None
    return model


def _load_portable_model(engine: str):
    """Load a cross-platform PyTorch/CPU TTS model (`chatterbox_torch`, `f5_torch`, `pocket`)."""
    global _LOADED_ENGINE, _LOADED_MODEL
    _unload_other_engine(engine)
    if _LOADED_ENGINE == engine and _LOADED_MODEL is not None:
        return _LOADED_MODEL
    logger.info("Loading local voice engine %s (%s)", engine, ENGINES[engine]["model"])
    if engine in ("chatterbox_torch", "f5_torch", "pocket"):
        try:
            import torch
            if _torch_device() == "cpu":
                torch.set_num_threads(max(1, min(4, (os.cpu_count() or 2) // 2)))
        except Exception:
            pass
    if engine == "chatterbox_torch":
        _patch_chatterbox_watermarker()
        dev = _torch_device()
        try:
            from chatterbox.tts_turbo import ChatterboxTurboTTS
            model = ChatterboxTurboTTS.from_pretrained(device=dev)
        except Exception:
            from chatterbox.tts import ChatterboxTTS
            model = ChatterboxTTS.from_pretrained(device=dev)
    elif engine == "f5_torch":
        from f5_tts.api import F5TTS
        model = F5TTS()
    elif engine == "pocket":
        from pocket_tts import TTSModel
        model = TTSModel.load_model()
    else:
        raise ValueError(f"Unsupported portable voice engine: {engine!r}")
    _LOADED_ENGINE = engine
    _LOADED_MODEL = model
    return model


def preload(engine: str | None = None) -> None:
    """Warm up the active local TTS model and reference audio once on the dedicated worker thread."""
    if not (is_available() and is_configured()):
        return
    _MLX_EXECUTOR.submit(_preload_locked, engine).result()


def _preload_locked(engine: str | None = None):
    global _CHATTERBOX_COND_KEY
    with _LOCK:
        eng = active_engine(engine)
        if eng == "f5":
            return _load_model_and_ref()
        if eng in PORTABLE_ENGINES:
            model = _load_portable_model(eng)
            if eng == "pocket":
                vid, ref_wav, _ref_txt, mtime = _resolve_ref_files()
                cached = _POCKET_STATE_CACHE.get(vid)
                if cached is None or cached[0] != mtime:
                    _POCKET_STATE_CACHE[vid] = (mtime, model.get_state_for_audio_prompt(str(ref_wav)))
            return model
        model = _load_mlx_audio_model(eng)
        if eng == "chatterbox":
            vid, ref_wav, _ref_txt, mtime = _resolve_ref_files()
            if _CHATTERBOX_COND_KEY != (vid, mtime) and hasattr(model, "prepare_conditionals"):
                model.prepare_conditionals(str(ref_wav))
                _CHATTERBOX_COND_KEY = (vid, mtime)
        return model


def _cache_dir(vid: str) -> Path:
    return _voices_root() / vid / "cache"


def _clean_text(text: str) -> str:
    try:
        from .. import voice as harness_voice
        return harness_voice.pronounce_for_tts(text)
    except Exception:
        return " ".join((text or "").split()).strip()


def _cache_key(
    ref_mtime: float,
    clean: str,
    steps: int,
    speed: float,
    engine: str | None = None,
) -> str:
    eng = active_engine(engine)
    raw = f"{eng}:{ref_mtime:.6f}:{int(steps)}:{float(speed):.3f}:{clean}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def _cache_entry_path(
    text: str,
    *,
    voice_id: str | None = None,
    steps: int = DEFAULT_STEPS,
    speed: float = 1.0,
    engine: str | None = None,
) -> tuple[str, float, str, Path, str] | None:
    clean = _clean_text(text)
    if not clean:
        return None
    vid = active_voice_id(voice_id)
    if not vid:
        return None
    ref_wav = _voices_root() / vid / "ref.wav"
    if not ref_wav.is_file():
        return None
    mtime = ref_wav.stat().st_mtime
    eng = active_engine(engine)
    key = _cache_key(mtime, clean, steps, speed, eng)
    return vid, mtime, clean, _cache_dir(vid) / f"{key}.pcm", eng


def is_phrase_cached(
    text: str,
    *,
    voice_id: str | None = None,
    steps: int = DEFAULT_STEPS,
    speed: float = 1.0,
    engine: str | None = None,
) -> bool:
    info = _cache_entry_path(text, voice_id=voice_id, steps=steps, speed=speed, engine=engine)
    if not info:
        return False
    p = info[3]
    try:
        return p.is_file() and p.stat().st_size > 0
    except OSError:
        return False


def lookup_cached_pcm(
    text: str,
    *,
    voice_id: str | None = None,
    steps: int = DEFAULT_STEPS,
    speed: float = 1.0,
    engine: str | None = None,
) -> tuple[bytes, int] | None:
    """Return cached (int16_mono_pcm, sample_rate) from disk in <1 ms, or None on miss."""
    info = _cache_entry_path(text, voice_id=voice_id, steps=steps, speed=speed, engine=engine)
    if not info:
        return None
    p = info[3]
    try:
        if not p.is_file():
            return None
        data = p.read_bytes()
        if not data:
            return None
        return data, SAMPLE_RATE
    except OSError:
        return None


def _write_cache_pcm(
    vid: str,
    ref_mtime: float,
    clean: str,
    steps: int,
    speed: float,
    pcm: bytes,
    engine: str | None = None,
) -> None:
    if not vid or not pcm:
        return
    cdir = _cache_dir(vid)
    try:
        cdir.mkdir(mode=0o700, parents=True, exist_ok=True)
        key = _cache_key(ref_mtime, clean, steps, speed, engine)
        dst = cdir / f"{key}.pcm"
        tmp = cdir / f".{key}.{os.getpid()}.tmp"
        tmp.write_bytes(pcm)
        os.chmod(tmp, 0o600)
        os.replace(tmp, dst)
        # Prune oldest entries if cache exceeds MAX_CACHE_ENTRIES
        entries = sorted(cdir.glob("*.pcm"), key=lambda x: x.stat().st_mtime, reverse=True)
        for old in entries[MAX_CACHE_ENTRIES:]:
            try:
                old.unlink()
            except OSError:
                pass
    except OSError as exc:
        logger.debug("custom voice cache write skipped: %s", exc)


def prewarm_phrase(
    text: str,
    *,
    voice_id: str | None = None,
    steps: int = DEFAULT_STEPS,
    speed: float = 1.0,
    engine: str | None = None,
) -> bool:
    """Ensure `text` is synthesized and cached on disk for the active (or specified) custom voice."""
    clean = _clean_text(text)
    if not clean or not (is_available() and is_configured()):
        return False
    if is_phrase_cached(clean, voice_id=voice_id, steps=steps, speed=speed, engine=engine):
        return True
    try:
        synthesize_pcm(clean, voice_id=voice_id, steps=steps, speed=speed, use_cache=True, engine=engine)
        return True
    except Exception as exc:
        logger.warning("custom voice prewarm failed: %s", exc)
        return False


def _split_first_clause(text: str, *, min_chars: int = 10, max_chars: int = 90) -> list[str]:
    """Split off a short first clause/piece so a non-streaming model can start audio sooner."""
    text = (text or "").strip()
    if not text:
        return []
    for m in re.finditer(r"(?:[,;:](?=\s)|[.!?](?=\s|$))", text):
        cut = m.end()
        if cut < min_chars:
            continue
        head, tail = text[:cut].strip(), text[cut:].strip()
        if head and tail:
            return [head, tail]
        break
    if len(text) > max_chars:
        cut = text.rfind(" ", min_chars, max_chars + 1)
        if cut > 0:
            head, tail = text[:cut].strip(), text[cut:].strip()
            if head and tail:
                return [head, tail]
    return [text]


def _streaming_speech_pieces(clean: str) -> list[str]:
    base = _split_speech_chunks(clean)
    if not base:
        return []
    first = _split_first_clause(base[0])
    return (first + base[1:]) if first else base


def _split_speech_chunks(clean: str) -> list[str]:
    """Split text into sentences and break overly long sentences at natural clause boundaries
    so the first audio chunk streams sooner."""
    try:
        from f5_tts_mlx.generate import split_sentences
        raw = [s.strip() for s in split_sentences(clean) if s.strip()] or [clean]
    except Exception:
        raw = [s.strip() for s in re.split(r"(?<=[.!?])\s+", clean) if s.strip()] or [clean]
    out: list[str] = []
    for sent in raw:
        if len(sent) <= 150:
            out.append(sent)
            continue
        # Split on clause punctuation while keeping chunks >= 45 chars so prosody stays natural.
        parts = re.split(r"(?<=[;:,—–])\s+", sent)
        buf = ""
        for p in parts:
            if not p:
                continue
            cand = f"{buf} {p}".strip() if buf else p
            if len(cand) >= 60 and len(buf) >= 40:
                out.append(buf)
                buf = p
            else:
                buf = cand
        if buf:
            out.append(buf)
    return out or [clean]


def _float_to_pcm(arr, *, normalize: bool = True) -> bytes:
    _np = _ensure_numpy()
    if _np is None:
        raise RuntimeError("numpy is required for local voice synthesis.")
    arr = _np.nan_to_num(arr, nan=0.0, posinf=1.0, neginf=-1.0)
    if normalize:
        peak = float(_np.max(_np.abs(arr))) if arr.size else 0.0
        if 0.01 < peak < 0.85:
            arr = arr * min(0.85 / peak, 2.5)
    arr = _np.clip(arr, -1.0, 1.0)
    return (arr * 32767.0).astype(_np.int16).tobytes()


def _synthesize_f5_chunk_impl(
    sent: str,
    *,
    voice_id: str | None = None,
    steps: int = DEFAULT_STEPS,
    speed: float = 1.0,
) -> bytes:
    """Synthesize a single sentence/chunk with F5-TTS on `_MLX_EXECUTOR` -> int16 mono PCM bytes."""
    with _LOCK:
        import mlx.core as mx
        from f5_tts_mlx.generate import FRAMES_PER_SEC, estimated_duration
        from f5_tts_mlx.utils import convert_char_to_pinyin

        model, ref_audio, ref_txt = _load_model_and_ref(voice_id)
        ref_sec = float(ref_audio.shape[0]) / SAMPLE_RATE
        est_sec = float(estimated_duration(ref_audio, ref_txt, sent, speed))
        if est_sec - ref_sec < 1.8:
            est_sec += 0.35
        dur = int(est_sec * FRAMES_PER_SEC)
        prompt = convert_char_to_pinyin([f"{ref_txt} {sent}"])
        wave_arr, _ = model.sample(
            mx.expand_dims(ref_audio, axis=0),
            text=prompt,
            duration=dur,
            steps=steps,
            method="euler",
            cfg_strength=2.0,
            sway_sampling_coef=-1.0,
            speed=speed,
        )
        wave_arr = wave_arr[ref_audio.shape[0]:]
        mx.eval(wave_arr)
        return _float_to_pcm(np.asarray(wave_arr, dtype=np.float32))


def _iter_mlx_audio_chunks(
    clean: str,
    *,
    engine: str,
    voice_id: str | None = None,
    first_piece: bool = False,
) -> Iterator[tuple[bytes, int]]:
    """Yield (pcm_bytes, sample_rate) chunks from an mlx-audio engine on `_MLX_EXECUTOR`."""
    global _CHATTERBOX_COND_KEY
    with _LOCK:
        import mlx.core as mx

        vid, ref_wav, ref_txt_path, mtime = _resolve_ref_files(voice_id)
        model = _load_mlx_audio_model(engine)
        sr = int(getattr(model, "sample_rate", SAMPLE_RATE) or SAMPLE_RATE)

        if engine == "chatterbox":
            if _CHATTERBOX_COND_KEY != (vid, mtime):
                if hasattr(model, "prepare_conditionals"):
                    model.prepare_conditionals(str(ref_wav))
                    _CHATTERBOX_COND_KEY = (vid, mtime)
                    ref_arg = None
                else:
                    ref_arg = str(ref_wav)
            else:
                ref_arg = None
            pieces = _streaming_speech_pieces(clean) if first_piece else [clean]

            def _generate(idx: int, piece: str):
                return model.generate(
                    text=piece,
                    ref_audio=ref_arg,
                    stream=True,
                    streaming_interval=0.3 if idx == 0 else 0.8,
                )
        elif engine == "qwen3":
            ref_tx = ref_txt_path.read_text(encoding="utf-8").strip()
            pieces = _streaming_speech_pieces(clean) if first_piece else [clean]

            def _generate(idx: int, piece: str):
                return model.generate(
                    text=piece,
                    ref_audio=str(ref_wav),
                    ref_text=ref_tx,
                    lang_code="english",
                    stream=True,
                    streaming_interval=0.3 if idx == 0 else 0.8,
                )
        else:
            raise ValueError(f"Unsupported mlx-audio engine: {engine!r}")

        for idx, piece in enumerate(pieces):
            for res in _generate(idx, piece):
                audio = res.audio
                if isinstance(audio, mx.array):
                    mx.eval(audio)
                    arr = np.asarray(audio, dtype=np.float32)
                else:
                    arr = np.asarray(audio, dtype=np.float32)
                if arr.ndim > 1:
                    arr = arr.reshape(-1)
                if arr.size == 0:
                    continue
                chunk_sr = int(getattr(res, "sample_rate", sr) or sr)
                # Don't per-chunk peak-normalize streaming slices (would pump gain between chunks).
                yield _float_to_pcm(arr, normalize=False), chunk_sr


def _tensor_to_float_np(audio):
    _np = _ensure_numpy()
    if _np is None:
        raise RuntimeError("numpy is required for local voice synthesis.")
    if hasattr(audio, "detach"):
        audio = audio.detach().cpu().float().numpy()
    arr = _np.asarray(audio, dtype=_np.float32)
    if arr.ndim > 1:
        arr = arr.reshape(-1)
    return arr


def _iter_portable_chunks(
    clean: str,
    *,
    engine: str,
    voice_id: str | None = None,
    speed: float = 1.0,
) -> Iterator[tuple[bytes, int]]:
    """Yield (pcm_bytes, sample_rate) sentence chunks from a cross-platform PyTorch/CPU engine."""
    with _LOCK:
        vid, ref_wav, ref_txt_path, mtime = _resolve_ref_files(voice_id)
        model = _load_portable_model(engine)
        chunks = _split_speech_chunks(clean)

        if engine == "chatterbox_torch":
            import torch
            sr = int(getattr(model, "sr", SAMPLE_RATE) or SAMPLE_RATE)
            with torch.inference_mode():
                for sent in chunks:
                    wav = model.generate(sent, audio_prompt_path=str(ref_wav))
                    arr = _tensor_to_float_np(wav)
                    if arr.size:
                        yield _float_to_pcm(arr, normalize=True), sr
        elif engine == "f5_torch":
            ref_tx = ref_txt_path.read_text(encoding="utf-8").strip()
            for sent in chunks:
                wav, sr, _ = model.infer(
                    ref_file=str(ref_wav),
                    ref_text=ref_tx,
                    gen_text=sent,
                    speed=speed,
                )
                arr = _tensor_to_float_np(wav)
                if arr.size:
                    yield _float_to_pcm(arr, normalize=True), int(sr or SAMPLE_RATE)
        elif engine == "pocket":
            sr = int(getattr(model, "sample_rate", SAMPLE_RATE) or SAMPLE_RATE)
            cached = _POCKET_STATE_CACHE.get(vid)
            if cached is None or cached[0] != mtime:
                state = model.get_state_for_audio_prompt(str(ref_wav))
                _POCKET_STATE_CACHE[vid] = (mtime, state)
            else:
                state = cached[1]
            for sent in chunks:
                wav = model.generate_audio(state, sent)
                arr = _tensor_to_float_np(wav)
                if arr.size:
                    yield _float_to_pcm(arr, normalize=True), sr
        else:
            raise ValueError(f"Unsupported portable engine: {engine!r}")


def _synthesize_pcm_impl(
    text: str,
    *,
    voice_id: str | None = None,
    steps: int = DEFAULT_STEPS,
    speed: float = 1.0,
    use_cache: bool = True,
    engine: str | None = None,
) -> tuple[bytes, int]:
    """Internal local TTS synthesis — MUST run on `_MLX_EXECUTOR`."""
    clean = _clean_text(text)
    if not clean:
        raise ValueError("No speakable text.")
    eng = active_engine(engine)
    if use_cache:
        hit = lookup_cached_pcm(clean, voice_id=voice_id, steps=steps, speed=speed, engine=eng)
        if hit is not None:
            return hit
    sr = SAMPLE_RATE
    if eng == "f5":
        chunks = _split_speech_chunks(clean)
        pcm_parts = [_synthesize_f5_chunk_impl(c, voice_id=voice_id, steps=steps, speed=speed) for c in chunks]
    elif eng in PORTABLE_ENGINES:
        pcm_parts = []
        for chunk_pcm, chunk_sr in _iter_portable_chunks(clean, engine=eng, voice_id=voice_id, speed=speed):
            sr = chunk_sr
            pcm_parts.append(chunk_pcm)
    else:
        pcm_parts = []
        for chunk_pcm, chunk_sr in _iter_mlx_audio_chunks(clean, engine=eng, voice_id=voice_id):
            sr = chunk_sr
            pcm_parts.append(chunk_pcm)
    pcm = b"".join(pcm_parts)
    if use_cache and pcm and len(clean) <= AUTO_CACHE_MAX_CHARS:
        info = _cache_entry_path(clean, voice_id=voice_id, steps=steps, speed=speed, engine=eng)
        if info:
            _write_cache_pcm(info[0], info[1], info[2], steps, speed, pcm, engine=eng)
    return pcm, sr


def synthesize_pcm(
    text: str,
    *,
    voice_id: str | None = None,
    steps: int = DEFAULT_STEPS,
    speed: float = 1.0,
    use_cache: bool = True,
    engine: str | None = None,
) -> tuple[bytes, int]:
    """Synthesize `text` in a local cloned voice -> (int16_mono_pcm_bytes, sample_rate)."""
    if use_cache:
        hit = lookup_cached_pcm(text, voice_id=voice_id, steps=steps, speed=speed, engine=engine)
        if hit is not None:
            return hit
    kw = {"voice_id": voice_id, "steps": steps, "speed": speed, "use_cache": use_cache}
    if engine is not None:
        kw["engine"] = engine
    return _MLX_EXECUTOR.submit(_synthesize_pcm_impl, text, **kw).result()


async def async_synthesize_pcm(
    text: str,
    *,
    voice_id: str | None = None,
    steps: int = DEFAULT_STEPS,
    speed: float = 1.0,
    use_cache: bool = True,
    engine: str | None = None,
) -> tuple[bytes, int]:
    """Async wrapper pinned to `_MLX_EXECUTOR` (safe to call from LiveKit/FastAPI event loops)."""
    if use_cache:
        hit = lookup_cached_pcm(text, voice_id=voice_id, steps=steps, speed=speed, engine=engine)
        if hit is not None:
            return hit
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(
        _MLX_EXECUTOR,
        lambda: _synthesize_pcm_impl(
            text, voice_id=voice_id, steps=steps, speed=speed, use_cache=use_cache, engine=engine
        ),
    )


async def async_stream_pcm(
    text: str,
    *,
    voice_id: str | None = None,
    steps: int = DEFAULT_STEPS,
    speed: float = 1.0,
    use_cache: bool = True,
    engine: str | None = None,
) -> AsyncIterator[tuple[bytes, int]]:
    """Yield (int16_mono_pcm_chunk, sample_rate) as chunks are synthesized to minimize time-to-first-audio.

    Cache hits (greetings, short acknowledgments) yield immediately without touching MLX.
    """
    clean = _clean_text(text)
    if not clean:
        return
    eng = active_engine(engine)
    if use_cache:
        hit = lookup_cached_pcm(clean, voice_id=voice_id, steps=steps, speed=speed, engine=eng)
        if hit is not None:
            yield hit
            return
    loop = asyncio.get_running_loop()
    collected: list[bytes] = []

    if eng == "f5":
        chunks = await loop.run_in_executor(_MLX_EXECUTOR, lambda: _split_speech_chunks(clean))
        for chunk in chunks:
            pcm = await loop.run_in_executor(
                _MLX_EXECUTOR,
                lambda c=chunk: _synthesize_f5_chunk_impl(c, voice_id=voice_id, steps=steps, speed=speed),
            )
            if pcm:
                if use_cache and len(clean) <= AUTO_CACHE_MAX_CHARS:
                    collected.append(pcm)
                yield pcm, SAMPLE_RATE
    else:
        q: asyncio.Queue[tuple[bytes, int] | BaseException | None] = asyncio.Queue()

        def _producer() -> None:
            try:
                gen = (
                    _iter_portable_chunks(clean, engine=eng, voice_id=voice_id, speed=speed)
                    if eng in PORTABLE_ENGINES
                    else _iter_mlx_audio_chunks(clean, engine=eng, voice_id=voice_id, first_piece=True)
                )
                for item in gen:
                    loop.call_soon_threadsafe(q.put_nowait, item)
            except BaseException as exc:
                loop.call_soon_threadsafe(q.put_nowait, exc)
            finally:
                loop.call_soon_threadsafe(q.put_nowait, None)

        _MLX_EXECUTOR.submit(_producer)
        while True:
            item = await q.get()
            if item is None:
                break
            if isinstance(item, BaseException):
                raise item
            pcm, sr = item
            if pcm:
                if use_cache and len(clean) <= AUTO_CACHE_MAX_CHARS:
                    collected.append(pcm)
                yield pcm, sr

    if use_cache and collected and len(clean) <= AUTO_CACHE_MAX_CHARS:
        info = _cache_entry_path(clean, voice_id=voice_id, steps=steps, speed=speed, engine=eng)
        if info:
            _write_cache_pcm(info[0], info[1], info[2], steps, speed, b"".join(collected), engine=eng)


def synthesize_wav(
    text: str,
    *,
    voice_id: str | None = None,
    steps: int = DEFAULT_STEPS,
    speed: float = 1.0,
    use_cache: bool = True,
    engine: str | None = None,
) -> bytes:
    pcm, sr = synthesize_pcm(
        text, voice_id=voice_id, steps=steps, speed=speed, use_cache=use_cache, engine=engine
    )
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm)
    return buf.getvalue()
