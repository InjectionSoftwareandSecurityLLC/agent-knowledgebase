"""Count General questions' Gemini requests per day (the free tier's limits are per model, per day).

Only General / Unified voice mode calls Gemini (a question, its tool round trips, a camera frame
with it); a direct chat turn never does, so this is the whole of KB Assistant's Gemini use. Every worker
process adds to one small file next to livekit.json, under a lock. No content is stored, only
counts and status metadata.

A model refused for its daily quota (429 with "per day") is marked used up until the day turns,
with the limit and reset time Google states in the refusal, so the next request goes to the next
model at once. On-demand `probe_pool()` checks live Google status with a 1-token request per model.
"""
from concurrent.futures import ThreadPoolExecutor
try:
    import fcntl
except ImportError:  # Windows: no fcntl
    fcntl = None  # type: ignore[assignment]
import json
import os
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from .config import CONFIG_PATH

# Gemini's per-day quotas reset at midnight Pacific time.
RESET_TZ = ZoneInfo("America/Los_Angeles")
RPM_COOLDOWN_S = 60.0
TRANSIENT_COOLDOWN_S = 90.0
TRANSIENT_COOLDOWNS_S = (90.0, 300.0, 900.0)
TRANSIENT_KINDS = ("timeout", "overloaded")
PROBE_TIMEOUT_S = 6.0


def usage_path() -> Path:
    return Path(os.environ.get("KB_GEMINI_USAGE") or CONFIG_PATH.parent / "gemini_usage.json")


def today() -> str:
    return datetime.now(RESET_TZ).date().isoformat()


def _empty() -> dict:
    return {"day": today(), "models": {}}


def _read(path: Path) -> dict:
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return _empty()
    return data if isinstance(data, dict) and data.get("day") == today() else _empty()


def _update(change) -> dict:
    path = usage_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.with_suffix(".lock"), "w") as lock:
        if fcntl is not None:
            fcntl.flock(lock, fcntl.LOCK_EX)
        data = _read(path)
        change(data)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1))
        tmp.replace(path)
        return data


def _daily_limit(error: str) -> int | None:
    """The limit in a free-tier daily-quota refusal, or None if the error is something else."""
    text = error or ""
    if "429" not in text and "RESOURCE_EXHAUSTED" not in text:
        return None
    if not re.search(r"per ?day|PerDay", text, re.I):
        return None
    m = re.search(r"limit: (\d+)", text) or re.search(r"'quotaValue': '(\d+)'", text) or re.search(r'"quotaValue":\s*"(\d+)"', text)
    return int(m.group(1)) if m else 0


def _quota_bucket_model(error: str) -> str:
    """Extract Google's quotaDimensions.model if Google aliases one model's quota to another."""
    text = error or ""
    m = re.search(r'"model":\s*"([^"]+)"', text) or re.search(r"'model':\s*'([^']+)'", text) or re.search(r"model:\s*([a-zA-Z0-9._-]+)", text)
    return m.group(1).strip() if m else ""


def _retry_delay_s(error: str) -> int | None:
    text = error or ""
    m = re.search(r'[\'"]retryDelay[\'"]:\s*[\'"](\d+)s[\'"]', text)
    if m:
        return int(m.group(1))
    m2 = re.search(r"retry in\s+(?:(\d+)h)?(?:(\d+)m)?(\d+)(?:\.\d+)?s", text, re.I)
    if m2:
        h = int(m2.group(1) or 0)
        mins = int(m2.group(2) or 0)
        secs = int(m2.group(3) or 0)
        return h * 3600 + mins * 60 + secs
    return None


def _classify_error(error: str) -> tuple[str, float]:
    """Return (kind, cooldown_seconds) for non-daily failures."""
    text = error or ""
    low = text.lower()
    if "429" in text or "resource_exhausted" in low:
        delay = _retry_delay_s(text)
        return "rate_limit", float(max(15, min(delay or int(RPM_COOLDOWN_S), 300)))
    if "thought_signature" in low:
        # Cross-model tool-call handoff mismatch; brief cooldown, not a quota problem.
        return "tool_ctx", 15.0
    if "404" in text or "no longer available" in low or "not_found" in low:
        return "unavailable", 3600.0
    if "503" in text or "unavailable" in low or "high demand" in low or "overloaded" in low:
        return "overloaded", TRANSIENT_COOLDOWN_S
    if "timeout" in low or "timed out" in low:
        return "timeout", TRANSIENT_COOLDOWN_S
    return "error", 30.0


def record(model: str, ok: bool, error: str = "", *, latency_ms: int | None = None, count_request: bool = True) -> dict:
    now = time.time()

    def _apply_daily(entry: dict, limit: int, delay: int | None, bucket: str) -> None:
        entry["used_up"] = True
        entry["last_error"] = "daily_quota"
        entry.pop("cooldown_until", None)
        if limit:
            entry["limit"] = limit
        if bucket and bucket != model:
            entry["quota_bucket"] = bucket
        if delay:
            reset_dt = datetime.now(RESET_TZ) + timedelta(seconds=delay)
            entry["reset_at"] = reset_dt.strftime("%H:%M %Z")

    def change(data: dict) -> None:
        m = data["models"].setdefault(model, {"requests": 0, "failed": 0})
        m["last_checked_at"] = round(now, 1)
        if latency_ms is not None:
            m["last_latency_ms"] = int(latency_ms)
        if ok:
            if count_request:
                m["requests"] = int(m.get("requests") or 0) + 1
            m["last_ok_at"] = round(now, 1)
            m.pop("used_up", None)
            m.pop("cooldown_until", None)
            m.pop("last_error", None)
            m.pop("transient_streak", None)
            return
        limit = _daily_limit(error)
        if limit is not None:
            # Don't inflate `failed` with repeated background recovery hits once already marked used_up.
            if not m.get("used_up"):
                m["failed"] = int(m.get("failed") or 0) + 1
            delay = _retry_delay_s(error)
            bucket = _quota_bucket_model(error)
            _apply_daily(m, limit, delay, bucket)
            if bucket and bucket != model:
                b_entry = data["models"].setdefault(bucket, {"requests": 0, "failed": 0})
                _apply_daily(b_entry, limit, delay, "")
            return
        kind, cool_s = _classify_error(error)
        existing_cool = float(m.get("cooldown_until") or 0.0) > now
        if not existing_cool:
            m["failed"] = int(m.get("failed") or 0) + 1
            if kind in TRANSIENT_KINDS:
                streak = int(m.get("transient_streak") or 0) + 1
                m["transient_streak"] = streak
                cool_s = TRANSIENT_COOLDOWNS_S[min(streak, len(TRANSIENT_COOLDOWNS_S)) - 1]
            else:
                m.pop("transient_streak", None)
        m["last_error"] = kind
        if not existing_cool:
            m["cooldown_until"] = round(now + cool_s, 1)
    return _update(change)


def cooldown_remaining(model: str) -> float:
    entry = _read(usage_path())["models"].get(model, {})
    until = float(entry.get("cooldown_until") or 0.0)
    return max(0.0, until - time.time())


def probe_one(api_key: str, model: str, timeout_s: float = PROBE_TIMEOUT_S) -> dict:
    """Send a minimal 1-token generateContent check to verify real Google free-tier availability."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    body = json.dumps({
        "contents": [{"parts": [{"text": "ok"}]}],
        "generationConfig": {"maxOutputTokens": 1},
    }).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            resp.read()
        ms = int(round((time.monotonic() - t0) * 1000))
        record(model, True, latency_ms=ms, count_request=True)
        return {"model": model, "ok": True, "latency_ms": ms}
    except urllib.error.HTTPError as exc:
        ms = int(round((time.monotonic() - t0) * 1000))
        err_body = exc.read().decode("utf-8", errors="replace")
        record(model, False, f"HTTP {exc.code} {err_body}", latency_ms=ms)
        return {"model": model, "ok": False, "status": exc.code, "latency_ms": ms}
    except Exception as exc:
        ms = int(round((time.monotonic() - t0) * 1000))
        record(model, False, str(exc), latency_ms=ms)
        return {"model": model, "ok": False, "error": str(exc), "latency_ms": ms}


def probe_pool(api_key: str, pool: list[str], timeout_s: float = PROBE_TIMEOUT_S) -> dict:
    """Probe every model in `pool` concurrently and return the updated usage snapshot."""
    if not api_key or not pool:
        return snapshot(pool=pool)
    with ThreadPoolExecutor(max_workers=min(len(pool), 6)) as ex:
        list(ex.map(lambda m: probe_one(api_key, m, timeout_s=timeout_s), pool))
    snap = snapshot(pool=pool)
    snap["probed_at"] = round(time.time(), 1)
    return snap


def snapshot(pool: list[str] | None = None) -> dict:
    data = _read(usage_path())
    now = time.time()
    data["total"] = sum(m.get("requests", 0) for m in data["models"].values())
    data["total_failed"] = sum(m.get("failed", 0) for m in data["models"].values())

    names: list[str] = list(pool or [])
    for m in data["models"]:
        if m not in names:
            names.append(m)

    pool_rows: list[dict] = []
    for name in names:
        raw = data["models"].get(name) or {}
        used = bool(raw.get("used_up"))
        cool_s = max(0, int(round(float(raw.get("cooldown_until") or 0.0) - now)))
        if used:
            state = "used_up"
        elif cool_s > 0:
            state = "cooling"
        else:
            state = "ready"
        row: dict = {
            "model": name,
            "state": state,
            "requests": int(raw.get("requests") or 0),
            "failed": int(raw.get("failed") or 0),
        }
        if raw.get("limit"):
            row["limit"] = int(raw["limit"])
        if cool_s > 0:
            row["cooldown_s"] = cool_s
        if raw.get("last_error") and state != "ready":
            row["last_error"] = str(raw["last_error"])
        if raw.get("reset_at") and used:
            row["reset_at"] = str(raw["reset_at"])
        if raw.get("last_latency_ms"):
            row["latency_ms"] = int(raw["last_latency_ms"])
        if raw.get("last_checked_at"):
            row["checked_at"] = float(raw["last_checked_at"])
        if raw.get("quota_bucket"):
            row["quota_bucket"] = str(raw["quota_bucket"])
        pool_rows.append(row)

    data["pool"] = pool_rows
    data["ready_count"] = sum(1 for r in pool_rows if r["state"] == "ready")
    return data


def used_up(model: str) -> bool:
    return bool(_read(usage_path())["models"].get(model, {}).get("used_up"))


def attach(llm_instance, model: str) -> None:
    """Count every request this LLM makes: one metrics event per answered request, one error
    event per failed attempt."""
    llm_instance.on("metrics_collected", lambda _m: _safe(record, model, True))
    llm_instance.on("error", lambda e: _safe(record, model, False, str(getattr(e, "error", e))))


def _safe(fn, *args) -> None:
    try:
        fn(*args)
    except Exception:  # counting must never break an answer
        pass
