"""Local, free text-to-speech for the "KB Assistant" voice assistant using macOS `say`.

The KB Assistant voice persona speaks through the host's built-in `say` command and
returns 16-bit PCM WAV audio that the browser can play directly. Text is cleaned
of Markdown before speaking so the synthesizer never reads formatting characters
aloud. Nothing here touches the network. On non-macOS hosts `available()` is
False and the browser falls back to the Web Speech `speechSynthesis` API.
"""
import asyncio
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from fastapi import HTTPException, Request, Response
from pydantic import BaseModel, Field

from . import voice_assets
from .persona import PersonaConfig, load_persona

DEFAULT_VOICE = "Daniel"
DEFAULT_RATE = 165
MAX_CHARS = 4000

# Default neutral voice prompt (configured persona overrides this via voice_prompt_for()).
HERMES_VOICE_PROMPT = PersonaConfig().effective_voice_prompt


def voice_prompt_for(cfg_data: dict | None = None) -> str:
    return load_persona(cfg_data).effective_voice_prompt


_VOICE_CACHE_TTL = 600
_voice_cache: tuple[float, list[dict]] | None = None


def tts_backend() -> str | None:
    if sys.platform == "darwin" and shutil.which("say"):
        return "macos-say"
    if sys.platform == "win32" and (shutil.which("powershell") or shutil.which("pwsh")):
        return "windows-sapi"
    if shutil.which("espeak-ng"):
        return "espeak-ng"
    if shutil.which("espeak"):
        return "espeak"
    return None


def available() -> bool:
    return tts_backend() is not None


def list_voices() -> list[dict]:
    """Return installed `say` voices, English first, cached for 600 seconds."""
    global _voice_cache
    if not available():
        return []
    now = time.monotonic()
    if _voice_cache is not None and now - _voice_cache[0] < _VOICE_CACHE_TTL:
        return _voice_cache[1]
    try:
        proc = subprocess.run(
            ["say", "-v", "?"],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if proc.returncode != 0:
        return []
    pattern = re.compile(
        # Newer macOS names some voices "Daniel (English (UK))" with ONE space before the
        # locale, so the separator is any whitespace and the locale may be e.g. "en_GB" or "yue_HK".
        r"^(?P<name>.+?)\s+(?P<lang>[a-z]{2,3}_[A-Z0-9]{2,3})\s+#\s*(?P<sample>.*)$"
    )
    voices: list[dict] = []
    for line in proc.stdout.splitlines():
        match = pattern.match(line)
        if not match:
            continue
        voices.append({
            "name": match.group("name").strip(),
            "lang": match.group("lang"),
            "sample": match.group("sample").strip(),
        })
    voices.sort(key=lambda v: (not v["lang"].startswith("en_"), v["name"].lower()))
    _voice_cache = (now, voices)
    return voices


def resolve_voice(voice: str | None) -> str:
    """Pick the `say` voice: the requested one if installed, else KB Assistant's default.

    Never returns None: an unset voice would make `say` use the Mac's system voice,
    which is how replies came out in two different voices (2026-12-17). "Daniel" also
    matches the newer "Daniel (English (UK))" listing.
    """
    names = [v["name"] for v in list_voices()]
    for want in (voice, DEFAULT_VOICE):
        if not want:
            continue
        if want in names:
            return want
        base = [n for n in names if n.split(" (")[0] == want]
        if base:
            return base[0]
    return DEFAULT_VOICE


def clean_for_speech(text: str) -> str:
    """Turn Markdown-ish text into plain prose suitable for speech.

    >>> clean_for_speech("# Greetings\\n**Seeker**, the [path](http://x) opens.")
    'Greetings Seeker, the path opens.'
    >>> clean_for_speech("Run this:\\n```\\nprint(1)\\n```\\nDone.")
    'Run this: (code omitted) Done.'
    >>> clean_for_speech("See `config.py` at https://example.com/x now.")
    'See config.py at a link now.'
    >>> clean_for_speech("| A | B |\\n| --- | --- |\\n| 1 | 2 |")
    'A, B 1, 2'
    >>> clean_for_speech("- *one*\\n- *two*")
    'one two'
    """
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"^\s*\*\*[^*\n]+\*\*\s*:?\s*", "", text)
    text = re.sub(r"```.*?```", " (code omitted) ", text, flags=re.S)
    text = re.sub(r"~~~.*?~~~", " (code omitted) ", text, flags=re.S)
    text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"https?://\S+", "a link", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"(?m)^\s{0,3}#{1,6}\s*", "", text)

    lines: list[str] = []
    for line in text.split("\n"):
        stripped = line.strip()
        if re.fullmatch(r"[\s|:\-]+", stripped) and "-" in stripped and "|" in stripped:
            continue
        if "|" in line:
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            line = ", ".join(c for c in cells if c)
        lines.append(line)
    text = "\n".join(lines)

    text = re.sub(r"(?m)^\s*(?:[-*+•]|\d+[.)])\s+", "", text)
    text = re.sub(r"\*\*|__|~~", "", text)
    text = re.sub(r"[*~]", "", text)
    text = re.sub(r"(?<![A-Za-z0-9])_|_(?![A-Za-z0-9])", "", text)
    text = re.sub(r"\s+", " ", text).strip()

    if len(text) > MAX_CHARS:
        window = text[:MAX_CHARS]
        cut = max(window.rfind(". "), window.rfind("! "), window.rfind("? "))
        if cut >= MAX_CHARS // 2:
            text = window[: cut + 1]
        else:
            cut2 = window.rfind(" ")
            text = window[:cut2] if cut2 > 0 else window
        text = text.rstrip()
    return text


# ---------------------------------------------------------------------------
# Developer-aware pronunciation normalizer (applied only right before TTS,
# never to on-screen transcripts or spoken_brief).
# ---------------------------------------------------------------------------

_EXT_SPOKEN: dict[str, str] = {
    "json": "jason",
    "jsonl": "jason L",
    "py": "pie",
    "pyc": "pie C",
    "pyi": "pie I",
    "js": "J S",
    "mjs": "M J S",
    "cjs": "C J S",
    "ts": "T S",
    "tsx": "T S X",
    "jsx": "J S X",
    "md": "M D",
    "yml": "yammel",
    "yaml": "yammel",
    "toml": "tommel",
    "html": "H T M L",
    "htm": "H T M",
    "css": "C S S",
    "scss": "S C S S",
    "sql": "sequel",
    "sqlite": "sequel-lite",
    "db": "D B",
    "sh": "S H",
    "zsh": "Z S H",
    "bash": "bash",
    "env": "env",
    "txt": "text",
    "csv": "C S V",
    "tsv": "T S V",
    "xml": "X M L",
    "svg": "S V G",
    "png": "P N G",
    "jpg": "jay-peg",
    "jpeg": "jay-peg",
    "webp": "web P",
    "gif": "gif",
    "wav": "wave",
    "mp3": "M P 3",
    "m4a": "M 4 A",
    "ogg": "ogg",
    "pcm": "P C M",
    "pdf": "P D F",
    "zip": "zip",
    "tar": "tar",
    "gz": "G Z",
    "log": "log",
    "conf": "conf",
    "cfg": "config",
    "ini": "innie",
    "rs": "R S",
    "go": "go",
    "rb": "R B",
    "c": "C",
    "h": "H",
    "cpp": "C plus plus",
    "hpp": "H plus plus",
    "plist": "P list",
    "lock": "lock",
    "whl": "wheel",
    "onnx": "onyx",
    "safetensors": "safe tensors",
}

_DOTFILES_SPOKEN: dict[str, str] = {
    "venv": "dot venv",
    "env": "dot env",
    "gitignore": "dot git ignore",
    "zshrc": "dot Z S H R C",
    "bashrc": "dot bash R C",
    "config": "dot config",
    "local": "dot local",
    "git": "dot git",
}

# Case-insensitive standalone technical terms.
_TERMS_CI: dict[str, str] = {
    "json": "jason",
    "jsonl": "jason L",
    "yaml": "yammel",
    "yml": "yammel",
    "toml": "tommel",
    "sqlite": "sequel-lite",
    "postgresql": "post-gres",
    "postgres": "post-gres",
    "mysql": "my sequel",
    "sql": "sequel",
    "sqli": "sequel injection",
    "osint": "OH-sint",
    "pytest": "pie test",
    "fastapi": "fast A P I",
    "asyncio": "async I O",
    "livekit": "live kit",
    "ffmpeg": "F F M peg",
    "kubectl": "kube control",
    "nginx": "engine X",
    "oauth": "oh-auth",
    "stdout": "standard out",
    "stderr": "standard error",
    "stdin": "standard in",
    "localhost": "local host",
    "regex": "redge-ex",
    "venv": "V env",
    "chmod": "change mod",
    "mkdir": "make dir",
    "sudo": "sue-doo",
    "csrf": "C surf",
    "devsecops": "dev sec ops",
    "devops": "dev ops",
    "secops": "sec ops",
    "openwakeword": "open wake word",
    "mlx": "M L X",
}

# Case-sensitive uppercase acronyms (avoid colliding with normal lowercase English words).
_ACRONYMS_CS: dict[str, str] = {
    "API": "A P I",
    "APIs": "A P I's",
    "CLI": "C L I",
    "URL": "U R L",
    "URLs": "U R L's",
    "HTTP": "H T T P",
    "HTTPS": "H T T P S",
    "SSH": "S S H",
    "TLS": "T L S",
    "SSL": "S S L",
    "DNS": "D N S",
    "TCP": "T C P",
    "UDP": "U D P",
    "JWT": "J W T",
    "XSS": "X S S",
    "SSRF": "S S R F",
    "RCE": "R C E",
    "LFI": "L F I",
    "TTS": "T T S",
    "STT": "S T T",
    "VAD": "V A D",
    "LLM": "L L M",
    "LLMs": "L L M's",
    "GPU": "G P U",
    "CPU": "C P U",
    "RAM": "ram",
    "WAV": "wave",
    "PCM": "P C M",
    "RTF": "R T F",
    "KB": "K B",
    "DB": "D B",
    "OS": "O S",
    "IP": "I P",
    "IPs": "I P's",
    "PR": "P R",
    "PRs": "P R's",
    "HTB": "H T B",
    "DFIR": "D F I R",
    "SIEM": "sim",
    "WAF": "waff",
    "SBOM": "S bomb",
    "UI": "U I",
    "UX": "U X",
    "CI": "C I",
    "CD": "C D",
    "MCP": "M C P",
    "SQL": "sequel",
    "PID": "P I D",
    "EOF": "E O F",
}

_EXT_PATTERN = re.compile(
    r"\b([A-Za-z0-9][A-Za-z0-9_-]*)\.(" + "|".join(sorted(_EXT_SPOKEN, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)
_DOTFILE_PATTERN = re.compile(
    r"(?<![A-Za-z0-9])\.(" + "|".join(sorted(_DOTFILES_SPOKEN, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)
_IPV4_PATTERN = re.compile(r"\b(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})\b")
_VER_PATTERN = re.compile(r"\b(v)?(\d+\.\d+(?:\.\d+)*)\b", re.IGNORECASE)
_CVE_PATTERN = re.compile(r"\bCVE[- ](\d{4})[- ](\d+)\b", re.IGNORECASE)
_PATH_PATTERN = re.compile(r"(?<![A-Za-z0-9])([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+)\b")
_SNAKE_PATTERN = re.compile(r"\b([A-Za-z0-9]+(?:_[A-Za-z0-9]+)+)\b")
_CAMEL_PATTERN = re.compile(r"\b([a-z]+[A-Z][A-Za-z0-9]*)\b")
_TERM_CI_PATTERN = re.compile(
    r"\b(" + "|".join(re.escape(k) for k in sorted(_TERMS_CI, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)
_ACRONYM_CS_PATTERN = re.compile(
    r"\b(" + "|".join(re.escape(k) for k in sorted(_ACRONYMS_CS, key=len, reverse=True)) + r")\b"
)


def _split_identifier(token: str) -> str:
    """Turn snake_case or camelCase identifiers into spaced words."""
    s = token.replace("_", " ")
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", s)
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", s)
    return s


def pronounce_for_tts(text: str) -> str:
    """Normalize developer/technical prose so TTS engines pronounce filenames,
    extensions, versions, IPs, identifiers, and acronyms naturally without
    treating dots in filenames as sentence boundaries.

    >>> pronounce_for_tts("Checked zlive.json and custom_voice.py.")
    'Checked zlive dot jason and custom voice dot pie.'
    >>> pronounce_for_tts("Fixed UI/UX in showOnScreen for CVE-2025-1234.")
    'Fixed U I and U X in show On Screen for C V E 2025 1234.'
    """
    t = clean_for_speech(text)
    if not t:
        return ""

    # 1. Compound slash phrases before path handling
    t = re.sub(r"\bUI/UX\b", "U I and U X", t, flags=re.IGNORECASE)
    t = re.sub(r"\bCI/CD\b", "C I C D", t, flags=re.IGNORECASE)

    # 2. Operators and arrows
    t = t.replace("→", " to ").replace("->", " to ").replace("=>", " to ")
    t = t.replace(">=", " greater than or equal to ")
    t = t.replace("<=", " less than or equal to ")
    t = t.replace("!=", " not equal to ")
    t = t.replace("==", " equals ")

    # 3. CVEs: CVE-2024-12345 -> C V E 2024 12345
    t = _CVE_PATTERN.sub(r"C V E \1 \2", t)

    # 4. IPv4 addresses: 127.0.0.1 -> 127 dot 0 dot 0 dot 1
    t = _IPV4_PATTERN.sub(r"\1 dot \2 dot \3 dot \4", t)

    # 5. File paths (e.g. core/harness/voice.py -> core slash harness slash voice.py)
    #    Skip short plain English pairs like on/off, and/or, yes/no, or fractions like 2/3.
    _SKIP_SLASH = {"on/off", "and/or", "yes/no", "read/write", "true/false", "in/out", "up/down", "w/o"}
    def _path_repl(m: re.Match) -> str:
        raw = m.group(1)
        if raw.lower() in _SKIP_SLASH or re.fullmatch(r"\d+/\d+", raw):
            return raw
        # Only rewrite as a path if it has 2+ slashes OR contains an extension / underscore / dotfile
        if raw.count("/") >= 2 or "." in raw or "_" in raw or "-" in raw:
            return " slash ".join(p for p in raw.split("/") if p)
        return raw
    t = _PATH_PATTERN.sub(_path_repl, t)

    # 6. Filenames with known extensions: zlive.json -> zlive dot jason
    def _ext_repl(m: re.Match) -> str:
        stem, ext = m.group(1), m.group(2).lower()
        spoken_ext = _EXT_SPOKEN.get(ext, ext)
        return f"{_split_identifier(stem)} dot {spoken_ext}"
    t = _EXT_PATTERN.sub(_ext_repl, t)

    # 7. Dotfiles: .venv -> dot venv
    t = _DOTFILE_PATTERN.sub(lambda m: _DOTFILES_SPOKEN[m.group(1).lower()], t)

    # 8. Versions & decimals: v3.14.8 -> version 3 point 14 point 8; 2.5 -> 2 point 5
    def _ver_repl(m: re.Match) -> str:
        prefix = "version " if m.group(1) else ""
        parts = m.group(2).split(".")
        return prefix + " point ".join(parts)
    t = _VER_PATTERN.sub(_ver_repl, t)

    # 9. Split snake_case and camelCase identifiers
    t = _SNAKE_PATTERN.sub(lambda m: _split_identifier(m.group(1)), t)
    t = _CAMEL_PATTERN.sub(lambda m: _split_identifier(m.group(1)), t)

    # 10. Hyphenated model/package tokens like f5-tts-mlx -> F 5 T T S M L X
    t = re.sub(r"\bf5-tts-mlx\b", "F 5 T T S M L X", t, flags=re.IGNORECASE)
    t = re.sub(r"\bmlx-audio\b", "M L X audio", t, flags=re.IGNORECASE)
    t = re.sub(r"\bkb-harness\b", "K B harness", t, flags=re.IGNORECASE)
    t = re.sub(r"\bkb-tool\b", "K B tool", t, flags=re.IGNORECASE)
    t = re.sub(r"\bkb-theme\b", "K B theme", t, flags=re.IGNORECASE)

    # 11. Known technical terms (case-insensitive) & uppercase acronyms (case-sensitive)
    t = _TERM_CI_PATTERN.sub(lambda m: _TERMS_CI[m.group(1).lower()], t)
    t = _ACRONYM_CS_PATTERN.sub(lambda m: _ACRONYMS_CS[m.group(1)], t)

    # Normalize extra whitespace
    t = re.sub(r"\s+", " ", t).strip()
    return t


def synthesize(text: str, voice: str | None = None, rate: int | None = None) -> bytes:
    backend = tts_backend()
    if not backend:
        raise RuntimeError("No local text-to-speech engine found (macOS say, Linux espeak-ng/espeak, or Windows SAPI).")
    try:
        speed = int(rate) if rate is not None else DEFAULT_RATE
    except (TypeError, ValueError):
        speed = DEFAULT_RATE
    speed = max(90, min(260, speed))

    cleaned = pronounce_for_tts(text)
    if not cleaned.strip():
        raise ValueError("Nothing to speak after cleaning the text.")

    txt_path: str | None = None
    wav_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", suffix=".txt", delete=False, encoding="utf-8"
        ) as fh:
            fh.write(cleaned)
            txt_path = fh.name
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as fh:
            wav_path = fh.name

        if backend == "macos-say":
            chosen = resolve_voice(voice)
            cmd = [
                "say", "-v", chosen,
                "-r", str(speed),
                "-f", txt_path,
                "-o", wav_path,
                "--file-format=WAVE",
                "--data-format=LEI16@22050",
            ]
        elif backend in ("espeak-ng", "espeak"):
            cmd = [backend, "-s", str(speed), "-f", txt_path, "-w", wav_path]
            if voice:
                cmd[1:1] = ["-v", voice]
        elif backend == "windows-sapi":
            ps = shutil.which("pwsh") or shutil.which("powershell") or "powershell"
            sapi_rate = max(-10, min(10, int((speed - 165) / 12)))
            script = (
                "Add-Type -AssemblyName System.Speech; "
                "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                f"$s.Rate = {sapi_rate}; "
                f"$s.SetOutputToWaveFile('{wav_path}'); "
                f"$s.Speak([System.IO.File]::ReadAllText('{txt_path}', [System.Text.Encoding]::UTF8)); "
                "$s.Dispose();"
            )
            cmd = [ps, "-NoProfile", "-NonInteractive", "-Command", script]
        else:
            raise RuntimeError(f"Unsupported TTS backend: {backend}")

        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(f"{backend} timed out") from exc
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip() or f"{backend} failed")
        return Path(wav_path).read_bytes()
    finally:
        for path in (txt_path, wav_path):
            if path:
                try:
                    os.unlink(path)
                except OSError:
                    pass


def register(app, cfg, require_auth) -> None:
    class TTSRequest(BaseModel):
        text: str = Field(min_length=1, max_length=20000)
        voice: str | None = None
        rate: int | None = None

    @app.get("/api/voice/info")
    async def api_voice_info(request: Request):
        require_auth(request, cfg.data["auth"])
        voice_cfg = cfg.data.get("voice") or {}
        return {
            "available": available(),
            "default_voice": DEFAULT_VOICE,
            "default_rate": DEFAULT_RATE,
            "voices": list_voices(),
            "voice": voice_cfg.get("voice") or DEFAULT_VOICE,
            "rate": voice_cfg.get("rate") or DEFAULT_RATE,
            # On-device wake word: True once `python -m core.harness.voice_assets` has run.
            "wake_local": voice_assets.available(),
        }

    @app.post("/api/voice/tts")
    async def api_voice_tts(body: TTSRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        if not available():
            raise HTTPException(
                status_code=501,
                detail="Text-to-speech is not available on this host.",
            )
        try:
            wav = await asyncio.to_thread(synthesize, body.text, body.voice, body.rate)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except RuntimeError as exc:
            raise HTTPException(status_code=500, detail=str(exc))
        return Response(
            content=wav,
            media_type="audio/wav",
            headers={"Cache-Control": "no-store"},
        )
