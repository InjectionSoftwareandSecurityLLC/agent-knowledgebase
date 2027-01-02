"""Live usage-window tracking and model-first auto-selection for KB Harness.

Combines:
1. Live CLI usage probes per adapter: `agy usage --json` (5-hour and weekly
   buckets per model group) and Claude Code's `/usage` report (session and
   weekly limits for the claude.ai subscription). Adapters that cannot report
   usage say so (`unknown` / `metered`) instead of pretending to be full.
2. Persistent runtime rate-limit / cooldown tracking in
   `~/.config/kb-harness/quota_state.json`, so an adapter that hits a 429 or a
   usage limit is cooled down until its reset time and bypassed.
3. Model-first ranking: every (adapter, model id) is parsed into a model
   *family* (e.g. "Claude Opus 5.6") and an *effort* level. `recommend_best`
   picks the strongest family with headroom (Opus 5.6 High by default), then
   the best harness for that model; `build_catalog` gives the UI one card per
   (model family, harness) with every effort that harness can run and its live window.

Statuses used throughout: ok · low · exhausted · busy (provider overloaded; short cooldown)
· unknown (usage not reported)
· metered (pay-per-token API key, no window) · free (no-cost model, no window)
· free-tier (free API key: small daily limits, prompts may be used for training; never
auto-picked) · key-unknown (API key whose tier isn't known yet) · unauthenticated.
"""
import datetime as dt
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .config import DEFAULT_CONFIG_DIR, write_private_json
from .usage import estimate_usage, normalize_usage

PROBE_TTL_SECONDS = 45.0
DEFAULT_COOLDOWN_SECONDS = 15 * 60

RATE_LIMIT_RE = re.compile(
    r"(rate[\s_-]*limit|usage[\s_-]*limit|hit your limit|quota[\s_-]*exceeded|"
    r"resource[\s_-]*exhausted|too many requests|\b429\b|5-hour limit|weekly limit|"
    r"capacity[\s_-]*exhausted|credit balance is too low|out of (?:extra )?usage|"
    r"free usage exceeded|free[\s_-]*tier[\s_-]*limit|daily[\s_-]*limit|monthly[\s_-]*limit|"
    r"limit[\s_-]*(?:reached|exceeded)|usage[\s_-]*cap|appears capped|"
    r"out of credits|insufficient credits)",
    re.I,
)
# Provider overload (HTTP 503/529, "high demand", "overloaded"): the provider is busy for
# everyone, not out of *your* quota. Retried with backoff, then a short cooldown that grows on
# repeats (OVERLOAD_COOLDOWN_MIN, doubling per consecutive overload, capped), so the quota
# stand-in only takes over when it persists.
OVERLOAD_RE = re.compile(
    r"(overloaded|high demand|(?:http|code|status|error)[\\\"':\s]{0,6}5(?:02|03|29)\b|"
    r"\b5(?:02|03|29)\s+(?:service|bad gateway|overloaded)|service[\s_-]*unavailable|"
    r"\"?status\\*\"?\s*:\s*\\*\"?UNAVAILABLE|temporarily unavailable|server is busy|"
    r"no capacity available)",
    re.I,
)
# Wording that only a quota/usage limit uses: wins over overload words in the same text.
QUOTA_ONLY_RE = re.compile(
    r"(usage[\s_-]*limit|hit your limit|quota|5-hour limit|weekly limit|"
    r"credit balance is too low|out of (?:extra )?usage|resource[\s_-]*exhausted|"
    r"free usage exceeded|free[\s_-]*tier[\s_-]*limit|usage[\s_-]*cap|appears capped)",
    re.I,
)
OVERLOAD_COOLDOWN_MIN = 5
OVERLOAD_COOLDOWN_MAX_MIN = 60
OVERLOAD_RETRY_DELAYS = (10, 30, 60)  # seconds between in-turn retries
LIMIT_LOG_NAME = "limit_events.jsonl"
USAGE_FILE_NAME = "model_usage.json"
USAGE_KEEP_DAYS = 45
ISO_TS_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2}))\b")

EFFORT_ORDER = ("low", "medium", "high", "xhigh", "max")
EFFORT_LABELS = {"low": "Low", "medium": "Medium", "high": "High", "xhigh": "XHigh", "max": "Max", "default": "Default"}
# High is the preferred default effort; higher efforts cost more of the window for little gain.
# `default` sits just below `high` (-0.05) so explicit `-high` wins on the same harness, while
# harnesses without effort suffixes (like `pi-durable`) still beat native harnesses on the same model.
EFFORT_ADJ = {"high": 0.0, "default": -0.05, "xhigh": -0.5, "max": -1.5, "medium": -2.5, "low": -7.0}
EFFORT_RE = re.compile(r"^(?P<base>.+?)[-:](?P<effort>low|medium|high|xhigh|max)$", re.I)

# (family_key, regex on the provider-stripped, effort-stripped id, label, base score, tier, vendor)
#
# Base scores order models by published evidence, not by vendor (reviewed 2026-12-23):
#   TB = Terminal-Bench 4.1 on vals.ai, one harness for every model (independent)
#   AA = Artificial Analysis Intelligence Index v5.1, best effort (independent)
#   FC = FrontierCode 2.0 Main, from Anthropic's 5.6 launch page (vendor-reported)
# Rows with no figures are older or unmeasured models, placed below their successors.
# Unlisted models score 50/"fast", so a new release must be added here to be auto-picked.
# The bare aliases `opus`/`sonnet` are what the Claude CLI resolves them to (5.6 since 2.1.357; 2.1.346 used 5.5).
FAMILIES: list[tuple[str, str, str, int, str, str]] = [
    ("claude-opus-5.6", r"^(claude-)?opus(-5-6)?$", "Claude Opus 5.6", 100, "flagship", "anthropic"),  # TB 67.2 AA 65 FC 57.6
    ("claude-fable-5.2", r"^(claude-)?fable-5-2$", "Claude Fable 5.2", 98, "flagship", "anthropic"),  # TB 66.2 AA 62 FC 50.2
    ("claude-mythos-5.2", r"^(claude-)?mythos-5-2$", "Claude Mythos 5.2", 97, "flagship", "anthropic"),
    ("gpt-6.3-astra", r"^gpt-6\.3-astra$", "GPT-6.3 Astra", 97, "flagship", "openai"),  # TB 71.7 AA 61 FC 44.1
    ("claude-sonnet-5.6", r"^(claude-)?sonnet(-5-6)?$", "Claude Sonnet 5.6", 94, "strong", "anthropic"),  # TB 62.6 AA 59 FC 52.1
    ("gemini-4-neon", r"^gemini-(4-)?neon$", "Gemini 4 Neon", 93, "flagship", "google"),  # TB 63.6 AA 59 FC 46.2
    ("gpt-6.2-astra", r"^gpt-6\.2-astra$", "GPT-6.2 Astra", 92, "flagship", "openai"),  # TB 65.7
    ("claude-opus-5.5", r"^(claude-)?opus-5-5$", "Claude Opus 5.5", 91, "flagship", "anthropic"),  # TB 62.1 AA 55 FC 47.3
    ("gemini-pro-orchestrator-neon", r"^gemini-pro-orchestrator-neon$", "Orchestrator (Neon)", 90, "flagship", "google"),
    ("claude-fable-5.1", r"^(claude-)?fable-5-1$", "Claude Fable 5.1", 90, "flagship", "anthropic"),
    ("claude-mythos-5.1", r"^(claude-)?mythos-5-1$", "Claude Mythos 5.1", 89, "flagship", "anthropic"),
    ("gemini-4-carbon", r"^gemini-(4-)?carbon$", "Gemini 4 Carbon", 89, "flagship", "google"),  # TB 64.1 AA 55
    ("claude-sonnet-5.5", r"^(claude-)?sonnet-5-5$", "Claude Sonnet 5.5", 88, "strong", "anthropic"),  # TB 63.6 AA 52 FC 42.2
    ("claude-fable-5", r"^(claude-)?fable-5$", "Claude Fable 5", 88, "flagship", "anthropic"),
    ("gemini-pro-orchestrator", r"^gemini-pro-orchestrator$", "Orchestrator (Carbon)", 87, "strong", "google"),
    ("gpt-6.2-sol", r"^gpt-6\.2-sol$", "GPT-6.2 Sol", 87, "strong", "openai"),  # TB 58.1 AA 54 FC 43.8
    ("claude-mythos-5", r"^(claude-)?mythos-5$", "Claude Mythos 5", 87, "flagship", "anthropic"),
    ("claude-opus-5", r"^(claude-)?opus-5$", "Claude Opus 5", 87, "flagship", "anthropic"),
    ("kimi-k3.1-pro", r"^kimi-k3\.1-pro$", "Kimi K3.1 Pro", 85, "strong", "other"),  # TB 64.1 AA 43
    ("gpt-6.1-sol", r"^gpt-6\.1-sol$", "GPT-6.1 Sol", 84, "strong", "openai"),  # TB 55.6
    ("gpt-6-astra", r"^gpt-6-astra$", "GPT-6 Astra", 84, "strong", "openai"),
    ("claude-opus-4.8", r"^(claude-)?opus-4-8$", "Claude Opus 4.8", 84, "flagship", "anthropic"),
    ("gemini-helium", r"^gemini-helium$", "Gemini Helium", 83, "strong", "google"),  # TB 47.0 AA 55 FC 37.0
    ("gemini-4-hydrogen", r"^gemini-4-hydrogen$", "Gemini 4 Hydrogen", 82, "strong", "google"),  # TB 53.5 AA 50
    ("claude-sonnet-5", r"^(claude-)?sonnet-5$", "Claude Sonnet 5", 82, "strong", "anthropic"),
    ("claude-opus-4.7", r"^(claude-)?opus-4-7$", "Claude Opus 4.7", 82, "flagship", "anthropic"),
    ("gpt-6.1-terra", r"^gpt-6\.1-terra$", "GPT-6.1 Terra", 80, "strong", "openai"),  # TB 51.0 AA 47
    ("gpt-6-sol", r"^gpt-6-sol$", "GPT-6 Sol", 80, "strong", "openai"),
    ("claude-opus-4.6", r"^(claude-)?opus-4-6$", "Claude Opus 4.6", 80, "flagship", "anthropic"),
    ("claude-sonnet-4.6", r"^(claude-)?sonnet-4-6$", "Claude Sonnet 4.6", 77, "strong", "anthropic"),
    ("gpt-5.6-sol", r"^gpt-5\.6-sol$", "GPT-5.6 Sol", 76, "strong", "openai"),
    ("gpt-5.3-codex", r"^gpt-5\.3-codex$", "GPT-5.3 Codex", 72, "strong", "openai"),
    ("gemini-2.5-pro", r"^gemini-2\.5-pro$", "Gemini 2.5 Pro", 71, "strong", "google"),
    ("deepseek-v4.1-flash", r"^deepseek-v4\.1-flash(-free)?$", "DeepSeek V4.1 Flash", 70, "fast", "other"),  # TB 45.0 AA 38
    ("claude-haiku-5.5", r"^(claude-)?haiku(-5-5)?$", "Claude Haiku 5.5", 62, "fast", "anthropic"),  # TB 35.9 AA 34
    ("grok-4.7", r"^grok-4\.7$", "Grok 4.7", 60, "fast", "other"),  # AA 34
    ("gemini-3.8-flash", r"^gemini-3\.8-flash$", "Gemini 3.8 Flash", 58, "fast", "google"),
    ("gemini-3.5-flash", r"^gemini-3\.5-flash$", "Gemini 3.5 Flash", 56, "fast", "google"),
    ("gemini-flash-latest", r"^gemini-flash-latest$", "Gemini Flash (latest)", 55, "fast", "google"),
    ("gemini-2.5-flash", r"^gemini-2\.5-flash$", "Gemini 2.5 Flash", 54, "fast", "google"),
    ("mai-code-2", r"^mai-code-2$", "MAI Code 2", 52, "fast", "other"),
    ("claude-haiku-4.5", r"^(claude-)?haiku-4-5(?:-\d{6,})?$", "Claude Haiku 4.5", 50, "fast", "anthropic"),
    ("gemini-auto", r"^(gemini-)?auto$", "Gemini CLI Auto", 50, "fast", "google"),
    ("gpt-6-luna", r"^gpt-6-luna$", "GPT-6 Luna", 48, "fast", "openai"),  # AA 24
    ("hy4-flash", r"^hy4-flash(-free)?$", "Hy4 Flash", 46, "fast", "other"),  # TB 14.1 AA 22
    ("gpt-5.6-luna", r"^gpt-5\.6-luna$", "GPT-5.6 Luna", 45, "fast", "openai"),
    ("mai-code-2-flash", r"^mai-code-2-flash$", "MAI Code 2 Flash", 45, "fast", "other"),
    ("gemini-3.1-flash-lite", r"^gemini-3\.1-flash-lite$", "Gemini 3.1 Flash Lite", 45, "fast", "google"),
]

# Specialized models stay selectable manually / via presets, never auto-defaulted.
# Match "colab-deepseek" (not bare "deepseek") so zero-retention OpenCode Zen DeepSeek models
# remain eligible for routing combos and fallback while on-demand Colab VM models stay manual-only.
AUTO_SKIP_SUBSTRINGS = ("colab-deepseek", "orchestrator")

# Harness preference tie-breaker within the same model family: prefer `pi-durable` first
# across every vendor, then fall back to the vendor's respective native harness wherever
# `pi-durable` does not support a model. Kept strictly < 1.0 so harness preference never
# inverts FAMILIES model priority.
HARNESS_AFFINITY = {
    "anthropic": {"pi-durable": 0.45, "claude": 0.30, "agy": 0.20, "pi": 0.10},
    "google": {"pi-durable": 0.45, "agy": 0.30, "gemini": 0.20, "pi": 0.10},
    "openai": {"pi-durable": 0.45, "pi": 0.30, "agy": 0.20, "opencode": 0.10},
    "other": {"pi-durable": 0.45, "pi": 0.30, "opencode": 0.20, "agy": 0.10},
}
HARNESS_NAMES = {
    "pi-durable": "Pi Durable",
    "agy": "Antigravity",
    "claude": "Claude Code",
    "gemini": "Gemini CLI",
    "pi": "Pi",
    "opencode": "OpenCode",
}


def _now_utc() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def parse_iso_dt(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    s = str(value).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(s)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(dt.timezone.utc)
    except ValueError:
        return None


def format_reset_eta(reset_iso: str | None) -> str:
    target = parse_iso_dt(reset_iso)
    if not target:
        return ""
    delta = int((target - _now_utc()).total_seconds())
    if delta <= 0:
        return "refreshing now"
    mins = delta // 60
    hours, rem_m = divmod(mins, 60)
    days, rem_h = divmod(hours, 24)
    if days > 0:
        return f"in {days}d {rem_h}h"
    if hours > 0:
        return f"in {hours}h {rem_m}m"
    return f"in {max(1, rem_m)}m"


def format_reset_when(reset_iso: str | None) -> str:
    """Absolute local reset time, e.g. 'Thu 12:00 AM' (or 'today 3:34 PM')."""
    target = parse_iso_dt(reset_iso)
    if not target:
        return ""
    local = target.astimezone()
    now_local = _now_utc().astimezone()
    clock = local.strftime("%I:%M %p").lstrip("0")
    if local.date() == now_local.date():
        return f"today {clock}"
    if local.date() == (now_local + dt.timedelta(days=1)).date():
        return f"tomorrow {clock}"
    if (local - now_local).days < 6:
        return f"{local.strftime('%a')} {clock}"
    return f"{local.strftime('%a %b')} {local.day}, {clock}"


def classify_remaining(remaining: float | None) -> str:
    if remaining is None:
        return "unknown"
    if remaining <= 0.001:
        return "exhausted"
    if remaining <= 0.10:
        return "low"
    return "ok"


def parse_model(adapter_id: str, model_id: str, label: str = "") -> dict:
    """Split an adapter's model id into family + effort and attach capability metadata."""
    mid = (model_id or "").strip()
    low = mid.lower()
    short = low.split("/", 1)[-1]
    effort = "default"
    base = short
    m = EFFORT_RE.match(short)
    if m:
        base, effort = m.group("base"), m.group("effort").lower()
    if not mid:
        # Adapter default model (no explicit id)
        if adapter_id == "claude":
            base = "sonnet"
        elif adapter_id == "gemini":
            base = "auto"
    if re.match(r"(claude-)?(opus|sonnet|haiku|fable|mythos)-", base):
        base = re.sub(r"(?<=\d)\.(?=\d)", "-", base)  # Copilot writes claude-opus-5.6
    for key, pat, flabel, score, tier, vendor in FAMILIES:
        if re.match(pat, base):
            return {
                "family": key,
                "family_label": flabel,
                "effort": effort,
                "base_score": score,
                "tier": tier,
                "vendor": vendor,
                "known": True,
            }
    # Unknown model: derive a readable family label from the adapter's label
    flabel = re.sub(r"\s*\((low|medium|high|xhigh|max|default)\)\s*$", "", label or mid, flags=re.I).strip()
    flabel = flabel.replace("google/", "") or mid or "Default"
    vendor = "anthropic" if any(t in base for t in ("claude", "opus", "sonnet", "haiku", "fable", "mythos")) else (
        "google" if "gemini" in base else ("openai" if base.startswith("gpt-") else "other"))
    return {
        "family": base or f"{adapter_id}-default",
        "family_label": flabel,
        "effort": effort,
        "base_score": 50,
        "tier": "fast",
        "vendor": vendor,
        "known": False,
    }


def score_model(adapter_id: str, model_id: str) -> tuple[int, str, str]:
    """Back-compat helper: (capability_score, tier, family)."""
    p = parse_model(adapter_id, model_id)
    return (int(p["base_score"] + EFFORT_ADJ.get(p["effort"], -1.0)), p["tier"], p["family"])


def is_auto_eligible(model_id: str) -> bool:
    mid = (model_id or "").strip().lower()
    return not any(tok in mid for tok in AUTO_SKIP_SUBSTRINGS)


def classify_provider_error(text: str) -> str | None:
    """"rate_limit" (your quota/usage is used up), "overloaded" (the provider is busy), or None."""
    t = text or ""
    if not t:
        return None
    if QUOTA_ONLY_RE.search(t):
        return "rate_limit"
    if OVERLOAD_RE.search(t):
        return "overloaded"
    if RATE_LIMIT_RE.search(t):
        return "rate_limit"
    return None


def looks_like_rate_limit(text: str) -> bool:
    return classify_provider_error(text) == "rate_limit"


def looks_like_overload(text: str) -> bool:
    return classify_provider_error(text) == "overloaded"


def _median(xs: list[float]) -> float | None:
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


_DUR_RE = re.compile(
    r"(?:resets?|retry|try again|available again|wait)\s*(?:in|after)?\s*:?\s*"
    r"(?P<dur>(?:\d+(?:\.\d+)?\s*(?:d|days?|h|hrs?|hours?|m|mins?|minutes?|s|secs?|seconds?)(?![a-z])[\s,]*(?:and\s*)?)+)",
    re.I,
)
_RETRY_DELAY_RE = re.compile(r"\"?retry_?delay\"?\s*[:=]\s*\"?(\d+(?:\.\d+)?)s", re.I)
_DUR_PART_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(d|days?|h|hrs?|hours?|m|mins?|minutes?|s|secs?|seconds?)(?![a-z])", re.I)
_CLOCK_RE = re.compile(
    r"resets?\s*(?:at\s*)?(?:(?P<mon>jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s*(?P<day>\d{1,2}),?\s*(?:at\s*)?)?"
    r"(?P<h>\d{1,2})(?::(?P<m>\d{2}))?\s*(?P<ap>am|pm)\b(?:\s*\((?P<tz>[A-Za-z_]+(?:/[A-Za-z_+-]+)*)\))?",
    re.I,
)
_EPOCH_RE = re.compile(r"(?:limit reached|reset)\S*\s*[|:]\s*(\d{10})\b", re.I)
_MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


def _seconds_from_duration(text: str) -> float:
    total = 0.0
    for num, unit in _DUR_PART_RE.findall(text):
        u = unit.lower()[0]
        total += float(num) * {"d": 86400, "h": 3600, "m": 60, "s": 1}[u]
    return total


def extract_reset_time_from_error(text: str, now: dt.datetime | None = None) -> str | None:
    """Find when a usage limit lifts, in any of the forms the CLIs print. Returns UTC ISO or None.

    Handles: ISO timestamps; "resets 10:20am (America/New_York)" and "resets Dec 18, 3pm" (clock
    time in the named zone, else this machine's zone; a time already past means tomorrow);
    "Resets in 148h19m39s" / "try again in 5 minutes" / "retryDelay": "36s"; and Claude's
    older "usage limit reached|<epoch seconds>".
    """
    text = text or ""
    now = now or _now_utc()
    m = ISO_TS_RE.search(text)
    if m:
        parsed = parse_iso_dt(m.group(1))
        if parsed:
            return parsed.isoformat()
    m = _EPOCH_RE.search(text)
    if m:
        return dt.datetime.fromtimestamp(int(m.group(1)), dt.timezone.utc).isoformat()
    m = _DUR_RE.search(text)
    if m:
        secs = _seconds_from_duration(m.group("dur"))
        if secs > 0:
            return (now + dt.timedelta(seconds=secs)).isoformat()
    m = _RETRY_DELAY_RE.search(text)
    if m:
        return (now + dt.timedelta(seconds=float(m.group(1)))).isoformat()
    m = _CLOCK_RE.search(text)
    if m:
        tz = None
        if m.group("tz"):
            try:
                from zoneinfo import ZoneInfo
                tz = ZoneInfo(m.group("tz"))
            except Exception:
                tz = None
        local_now = now.astimezone(tz) if tz else now.astimezone()
        hour = int(m.group("h")) % 12 + (12 if m.group("ap").lower() == "pm" else 0)
        minute = int(m.group("m") or 0)
        try:
            if m.group("mon"):
                month = _MONTHS.index(m.group("mon").lower()[:3]) + 1
                target = local_now.replace(month=month, day=int(m.group("day")), hour=hour, minute=minute, second=0, microsecond=0)
                if target < local_now - dt.timedelta(days=180):  # "Jan 2" seen in December
                    target = target.replace(year=target.year + 1)
            else:
                target = local_now.replace(hour=hour, minute=minute, second=0, microsecond=0)
                if target <= local_now:
                    target += dt.timedelta(days=1)
        except ValueError:
            return None
        return target.astimezone(dt.timezone.utc).isoformat()
    return None


def window_entry(remaining: float | None, reset_time: str | None) -> dict:
    """A normalized usage window: remaining fraction + reset time + labels."""
    return {
        "remaining": remaining,
        "reset_time": reset_time,
        "reset_eta": format_reset_eta(reset_time),
        "reset_when": format_reset_when(reset_time),
        "status": classify_remaining(remaining),
    }


def prev_active(entry: dict | None) -> bool:
    """True when a cooldown entry is still running (a repeat of the same outage, not a new one)."""
    until = parse_iso_dt((entry or {}).get("reset_time"))
    return bool(until and until > _now_utc())


class QuotaManager:
    """Thread-safe cache + persistent runtime cooldown store for adapter usage windows."""

    def __init__(self, config_dir: Path = DEFAULT_CONFIG_DIR):
        self._lock = threading.RLock()
        self.state_path = Path(config_dir) / "quota_state.json"
        self._cache: dict[str, tuple[float, dict]] = {}
        self._state = self._load_state()
        self._state.setdefault("key_tiers", {})
        # adapter id -> "auto" | "free" | "paid" (config adapters.billing); set by the server.
        self.billing_prefs: dict[str, str] = {}

    def _load_state(self) -> dict:
        if not self.state_path.is_file():
            return {"cooldowns": {}, "last_success": {}}
        try:
            raw = json.loads(self.state_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                raw.setdefault("cooldowns", {})
                raw.setdefault("last_success", {})
                return raw
        except (OSError, json.JSONDecodeError):
            pass
        return {"cooldowns": {}, "last_success": {}}

    def _save_state(self) -> None:
        try:
            write_private_json(self.state_path, self._state)
        except OSError:
            pass

    def _cooldown_key(self, adapter_id: str, model_id: str) -> str:
        return f"{adapter_id}:{model_id or '*'}"

    def _quota_group_for(self, adapter_id: str, model_id: str, reason: str = "") -> str:
        """Return shared quota group for adapters with split provider pools (e.g. agy: 'gemini' vs '3p')."""
        low_m = (model_id or "").strip().lower()
        if adapter_id in ("pi", "pi-durable"):  # one harness, a separate account per provider
            provider, sep, name = low_m.partition("/")
            if provider == "gemini-app" and "helium" in name:
                return "gemini-app-helium"  # Google offers it when the other Gemini App models are used up
            if provider == "antigravity":
                low_r = (reason or "").lower()
                if "third-party quota" in low_r or "third party quota" in low_r:
                    return "antigravity-3p"
                if any(tok in name for tok in ("claude", "gpt", "opus", "sonnet", "haiku", "fable", "mythos", "o1-", "o3-", "o4-")):
                    return "antigravity-3p"
                return "antigravity-gemini"
            return provider if sep else ""
        if adapter_id != "agy":
            return ""
        low_r = (reason or "").lower()
        if "third-party quota" in low_r or "third party quota" in low_r:
            return "3p"
        if any(tok in low_m for tok in ("claude", "gpt", "opus", "sonnet", "haiku", "fable", "mythos", "o1-", "o3-", "o4-")):
            return "3p"
        if "gemini" in low_m or "orchestrator" in low_m:
            return "gemini"
        return ""

    def _group_cooldown_key(self, adapter_id: str, group_id: str) -> str:
        return f"{adapter_id}:group:{group_id}"

    def record_rate_limit(
        self,
        adapter_id: str,
        model_id: str,
        reason: str,
        reset_time: str | None = None,
        kind: str = "rate_limit",
        log: bool = True,
    ) -> dict:
        """Mark an adapter/model as limited until reset_time. kind "rate_limit" (quota used up:
        default cooldown, or what the learned recovery times say) or "overloaded" (provider busy:
        a short cooldown that doubles on consecutive overloads)."""
        key = self._cooldown_key(adapter_id, model_id)
        parsed = parse_iso_dt(reset_time) or parse_iso_dt(extract_reset_time_from_error(reason))
        streak = 0
        if kind == "overloaded":
            with self._lock:
                st = self._state.setdefault("overload_streak", {})
                streak = int(st.get(key, 0)) + 1 if not reset_time else int(st.get(key, 0)) or 1
                st[key] = streak
        if not parsed or parsed <= _now_utc():
            if kind == "overloaded":
                mins = min(OVERLOAD_COOLDOWN_MAX_MIN, OVERLOAD_COOLDOWN_MIN * (2 ** max(0, streak - 1)))
                parsed = _now_utc() + dt.timedelta(minutes=mins)
            else:
                learned = self.learned_recovery_seconds(adapter_id, model_id)
                parsed = _now_utc() + dt.timedelta(seconds=learned or DEFAULT_COOLDOWN_SECONDS)
        entry = {
            "adapter": adapter_id,
            "model": model_id or "*",
            "kind": kind,
            "reason": (reason or ("Provider busy" if kind == "overloaded" else "Rate limit reached"))[:240],
            "reset_time": parsed.isoformat(),
            "recorded_at": _now_utc().isoformat(),
        }
        if streak:
            entry["streak"] = streak
        with self._lock:
            prev = self._state["cooldowns"].get(key)
            # Keep when the limit first started, so a recovery measures the whole outage.
            if prev and parse_iso_dt(prev.get("reset_time")) and parse_iso_dt(prev["reset_time"]) > _now_utc():
                entry["since"] = prev.get("since") or prev.get("recorded_at")
            else:
                entry["since"] = entry["recorded_at"]
            self._state["cooldowns"][key] = entry
            grp = self._quota_group_for(adapter_id, model_id, reason) if kind == "rate_limit" else ""
            if grp:
                gkey = self._group_cooldown_key(adapter_id, grp)
                self._state["cooldowns"][gkey] = {**entry, "quota_group": grp}
            self._cache.pop(adapter_id, None)
            self._save_state()
        if log and not prev_active(prev):
            self.log_limit_event(adapter_id, model_id, kind, reason, entry["reset_time"])
        return entry

    def record_success(self, adapter_id: str, model_id: str, via: str = "turn") -> None:
        recovered: list[dict] = []
        with self._lock:
            changed = False
            grp = self._quota_group_for(adapter_id, model_id)
            keys = [self._cooldown_key(adapter_id, model_id), self._cooldown_key(adapter_id, "*")]
            if grp:
                keys.append(self._group_cooldown_key(adapter_id, grp))
            for k in keys:
                if k in self._state["cooldowns"]:
                    recovered.append(self._state["cooldowns"].pop(k))
                    changed = True
                if self._state.get("overload_streak", {}).pop(k, None) is not None:
                    changed = True
            if not recovered:
                # A cooldown that expired on its own still ends an outage the log hasn't closed.
                open_ = self._state.get("open_limits", {}).pop(self._cooldown_key(adapter_id, model_id), None)
                if open_:
                    recovered.append(open_)
                    changed = True
            else:
                self._state.get("open_limits", {}).pop(self._cooldown_key(adapter_id, model_id), None)
            self._state["last_success"][self._cooldown_key(adapter_id, model_id)] = _now_utc().isoformat()
            # A finished turn burned tokens: re-probe live usage on next read
            self._cache.pop(adapter_id, None)
            if changed:
                self._save_state()
        for entry in recovered:
            since = parse_iso_dt(entry.get("since") or entry.get("recorded_at"))
            after = (_now_utc() - since).total_seconds() if since else None
            self._append_event({
                "event": "recovered", "adapter": adapter_id, "model": model_id or "*",
                "kind": entry.get("kind", "rate_limit"), "after_s": round(after) if after is not None else None, "via": via,
            })

    def active_cooldown(self, adapter_id: str, model_id: str) -> dict | None:
        now = _now_utc()
        with self._lock:
            expired: list[str] = []
            hit: dict | None = None
            grp = self._quota_group_for(adapter_id, model_id)
            keys = [self._cooldown_key(adapter_id, model_id)]
            if grp:
                keys.append(self._group_cooldown_key(adapter_id, grp))
            keys.append(self._cooldown_key(adapter_id, "*"))
            for k in keys:
                entry = self._state["cooldowns"].get(k)
                if not entry:
                    continue
                until = parse_iso_dt(entry.get("reset_time"))
                if until and until > now:
                    hit = dict(entry)
                    hit["reset_eta"] = format_reset_eta(entry.get("reset_time"))
                    hit["reset_when"] = format_reset_when(entry.get("reset_time"))
                    break
                expired.append(k)
            if expired:
                for k in expired:
                    self._state["cooldowns"].pop(k, None)
                self._save_state()
            return hit

    # ------------------------------------------------------------ limit log + usage stats
    # Measured, not looked up (maintainer, 2026-12-17): every limit/overload the harness sees and
    # every recovery go to limit_events.jsonl; requests and tokens per model per day go to
    # model_usage.json. stats_for() turns them into what the quota view, Auto and the fallback use.

    def _append_event(self, rec: dict) -> None:
        rec = {"at": _now_utc().isoformat(), **rec}
        try:
            path = self.state_path.parent / LIMIT_LOG_NAME
            with self._lock, open(path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            path.chmod(0o600)
        except OSError:
            pass

    def log_limit_event(self, adapter_id: str, model_id: str, kind: str, text: str, reset_time: str | None) -> None:
        today = self.usage_today(adapter_id, model_id)
        self._append_event({
            "event": "limited", "adapter": adapter_id, "model": model_id or "*", "kind": kind,
            "text": (text or "")[:400], "reset_time": reset_time,
            "stated_reset": bool(extract_reset_time_from_error(text or "")),
            "requests_today": today.get("requests", 0), "tokens_today": today.get("tokens", 0),
        })
        with self._lock:
            self._state.setdefault("open_limits", {})[self._cooldown_key(adapter_id, model_id)] = {
                "kind": kind, "since": _now_utc().isoformat(),
            }
            self._save_state()

    def read_events(self, days: int = 30) -> list[dict]:
        path = self.state_path.parent / LIMIT_LOG_NAME
        cutoff = _now_utc() - dt.timedelta(days=days)
        out: list[dict] = []
        try:
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    try:
                        rec = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    at = parse_iso_dt(rec.get("at"))
                    if at and at >= cutoff:
                        out.append(rec)
        except OSError:
            pass
        return out

    def _load_usage(self) -> dict:
        path = self.state_path.parent / USAGE_FILE_NAME
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            return raw if isinstance(raw, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}

    def record_usage(
        self,
        adapter_id: str,
        model_id: str,
        usage: dict | None,
        *,
        prompt_chars: int = 0,
        reply_chars: int = 0,
    ) -> None:
        """Count one finished turn: requests (usage["requests"], else 1) and tokens.

        When an adapter does not report token counts, falls back to a char-based
        estimate (~4 chars/token) and marks the row `estimated: True` so usage
        and cost rollups never drop finished turns to 0 tokens.
        """
        u = normalize_usage(usage) or estimate_usage(prompt_chars, reply_chars)
        inp, outp, cached, tot = (int(u.get(k) or 0) for k in ("input_tokens", "output_tokens", "cached_tokens", "total_tokens"))
        estimated = bool(u.get("estimated"))
        day = dt.datetime.now().strftime("%Y-%m-%d")
        key = self._cooldown_key(adapter_id, model_id)
        with self._lock:
            data = self._load_usage()
            row = data.setdefault(day, {}).setdefault(key, {"turns": 0, "requests": 0, "input": 0, "output": 0, "tokens": 0})
            row["turns"] += 1
            row["requests"] += max(1, int(u.get("requests") or 0))
            row["input"] += inp
            row["output"] += outp
            if cached:
                row["cached"] = int(row.get("cached") or 0) + cached
            row["tokens"] += tot
            if estimated:
                row["estimated"] = True
            for old_day in sorted(data)[:-USAGE_KEEP_DAYS]:
                data.pop(old_day, None)
            try:
                write_private_json(self.state_path.parent / USAGE_FILE_NAME, data)
            except OSError:
                pass

    def usage_today(self, adapter_id: str, model_id: str) -> dict:
        day = dt.datetime.now().strftime("%Y-%m-%d")
        return dict((self._load_usage().get(day) or {}).get(self._cooldown_key(adapter_id, model_id)) or {})

    def learned_recovery_seconds(self, adapter_id: str, model_id: str, min_samples: int = 2) -> float | None:
        """Median measured time from a rate limit to the model answering again, once there are
        enough samples; None until then (callers fall back to the default cooldown)."""
        xs = [e.get("after_s") for e in self.read_events() if e.get("event") == "recovered"
              and e.get("kind", "rate_limit") == "rate_limit" and e.get("adapter") == adapter_id
              and e.get("model") == (model_id or "*") and e.get("after_s")]
        if len(xs) < min_samples:
            return None
        return float(max(60, min(_median(xs) or 0, 24 * 3600)))

    def stats_for(self, adapter_id: str, model_id: str, events: list[dict] | None = None) -> dict:
        events = self.read_events() if events is None else events
        mine = [e for e in events if e.get("adapter") == adapter_id and e.get("model") == (model_id or "*")]
        limits = [e for e in mine if e.get("event") == "limited"]
        recs = [e for e in mine if e.get("event") == "recovered" and e.get("after_s")]
        out = {"today": self.usage_today(adapter_id, model_id), "limits_30d": len(limits)}
        quota_limits = [e for e in limits if e.get("kind") == "rate_limit"]
        if limits:
            out["last_limit"] = limits[-1].get("at")
            out["last_kind"] = limits[-1].get("kind")
        if quota_limits:
            out["median_requests_before_limit"] = _median([e.get("requests_today") for e in quota_limits if e.get("requests_today")])
            out["median_tokens_before_limit"] = _median([e.get("tokens_today") for e in quota_limits if e.get("tokens_today")])
        rl = [e["after_s"] for e in recs if e.get("kind", "rate_limit") == "rate_limit"]
        ov = [e["after_s"] for e in recs if e.get("kind") == "overloaded"]
        if rl:
            out["median_recovery_min"] = round((_median(rl) or 0) / 60, 1)
            out["recovery_samples"] = len(rl)
        if ov:
            out["median_busy_min"] = round((_median(ov) or 0) / 60, 1)
        out["overloads_30d"] = sum(1 for e in limits if e.get("kind") == "overloaded")
        return out

    def active_cooldowns(self) -> list[dict]:
        now = _now_utc()
        with self._lock:
            return [dict(e) for e in self._state["cooldowns"].values()
                    if (parse_iso_dt(e.get("reset_time")) or now) > now]

    def invalidate(self, adapter_id: str | None = None) -> None:
        with self._lock:
            if adapter_id:
                self._cache.pop(adapter_id, None)
            else:
                self._cache.clear()

    def _probe(self, registry, aid: str, override: str | None) -> dict:
        adapter = registry.get(aid)
        if adapter is None:
            return {"adapter": aid, "source": "none", "buckets": [], "model_quota": {}}
        try:
            q = adapter.get_quota(override_path=override)
        except Exception as exc:
            q = {"adapter": aid, "source": "error", "error": str(exc)[:200], "buckets": [], "model_quota": {}}
        return self.apply_key_tier(aid, q)

    # ---- API-key billing tier (free vs pay-as-you-go) -------------------------------------
    # Google offers no call that reports a key's tier. What it does show: a free-tier key's
    # 429 names a "...-FreeTier" quota (free_tier metric). So: the maintainer's setting wins;
    # else what a past error proved, remembered per key fingerprint (never the key); else
    # "tier unknown", which is not assumed to be pay-as-you-go.
    KEY_ENV = {
        "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
        "pi": ("GOOGLE_API_KEY", "GEMINI_API_KEY"),
        "pi-durable": ("GOOGLE_API_KEY", "GEMINI_API_KEY"),
    }

    @staticmethod
    def _pi_google_key() -> str | None:
        """The Google provider's API key from Pi's auth store (never exposed, only fingerprinted)."""
        agent_dir = Path(os.environ.get("PI_CODING_AGENT_DIR") or (Path.home() / ".pi" / "agent"))
        try:
            data = json.loads((agent_dir / "auth.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        entry = data.get("google") if isinstance(data, dict) else None
        if isinstance(entry, dict) and entry.get("type") == "api_key":
            key = entry.get("key")
            if isinstance(key, str) and key.strip():
                return key.strip()
        return None

    def key_fingerprint(self, adapter_id: str) -> str | None:
        import hashlib
        for var in self.KEY_ENV.get(adapter_id, ()):
            val = os.environ.get(var)
            if val:
                return hashlib.sha256(val.encode()).hexdigest()[:16]
        if adapter_id in ("pi", "pi-durable"):
            val = self._pi_google_key()
            if val:
                return hashlib.sha256(val.encode()).hexdigest()[:16]
        return None

    def key_tier(self, adapter_id: str) -> tuple[str, str]:
        """(tier, how): tier is free | paid | unknown."""
        pref = (self.billing_prefs.get(adapter_id) or "auto").lower()
        if pref not in ("free", "paid") and adapter_id == "pi-durable":
            pref = (self.billing_prefs.get("pi") or "auto").lower()
        if pref in ("free", "paid"):
            return pref, "set in Settings"
        fp = self.key_fingerprint(adapter_id)
        learned = (self._state.get("key_tiers") or {}).get(f"{adapter_id}:{fp}") if fp else None
        if not learned and adapter_id == "pi-durable" and fp:
            learned = (self._state.get("key_tiers") or {}).get(f"pi:{fp}")
        if learned:
            return learned["tier"], f"detected {learned.get('seen', '')[:10]} from a {learned.get('evidence', 'quota')} error"
        return "unknown", "not detected yet"

    def may_train(self, registry, adapter_id: str, model_id: str, override: str | None = None) -> bool:
        """Whether the provider may train on what this model is sent: a free model whose terms say so,
        or a free-tier Google key. Blocking (may probe the adapter); run it in a thread."""
        adapter = registry.get(adapter_id)
        if adapter is None:
            return False
        check = getattr(adapter, "may_train", None)  # a custom adapter may not have it
        if check and check(model_id):
            return True
        if adapter_id not in self.KEY_ENV or self.key_tier(adapter_id)[0] != "free":
            return False
        with self._lock:
            entry = self._cache.get(adapter_id)
        models = (entry[1] if entry else self._probe(registry, adapter_id, override)).get("model_quota") or {}
        rows = [models[model_id]] if model_id in models else list(models.values())
        return any((m or {}).get("status") == "free-tier" for m in rows)

    def learn_key_tier(self, adapter_id: str, error_text: str) -> str | None:
        """Record a key's tier when an error proves it. Returns the tier learned, if any."""
        if adapter_id not in self.KEY_ENV or not re.search(r"free[_-]?tier", error_text or "", re.I):
            return None
        fp = self.key_fingerprint(adapter_id)
        if not fp:
            return None
        with self._lock:
            self._state["key_tiers"][f"{adapter_id}:{fp}"] = {"tier": "free", "evidence": "FreeTier quota", "seen": _now_utc().isoformat()}
            self._cache.pop(adapter_id, None)
            self._save_state()
        return "free"

    def apply_key_tier(self, adapter_id: str, q: dict) -> dict:
        """Relabel an API-key adapter's report by its billing tier.

        Only api-key (metered) buckets/models change; usage windows and other providers
        on a multi-provider harness (Pi) are left as reported.
        """
        if adapter_id not in self.KEY_ENV or not q or not any(
            (m or {}).get("status") == "metered" for m in (q.get("model_quota") or {}).values()
        ):
            return q
        tier, how = self.key_tier(adapter_id)
        if tier == "paid":
            return q
        if tier == "free":
            note = (
                "free-tier Google API key: small daily limits; Google may use prompts to improve its products"
                if adapter_id == "gemini" else
                "free-tier Google API key: small daily limits; Google may use prompts to improve its products"
            )
            status, label = "free-tier", "API key (free tier)"
            plan = "Gemini API key (free tier)" if adapter_id == "gemini" else "Google API key (free tier)"
        else:
            status, label = "key-unknown", "API key (tier unknown)"
            note = "API key, tier unknown: tell the harness Free or Paid in Settings > Agents"
            plan = "Gemini API key (tier unknown)" if adapter_id == "gemini" else "Google API key (tier unknown)"
        q = dict(q)
        if adapter_id != "pi-durable" or not q.get("plan"):
            q["plan"] = plan
        q["key_tier"] = {"tier": tier, "how": how}

        def uses_google_key(text: str) -> bool:
            return adapter_id not in ("pi", "pi-durable") or "google" in text.lower()

        buckets = []
        for b in q.get("buckets") or []:
            b = dict(b)
            if b.get("status") == "metered" and uses_google_key(str(b.get("label") or b.get("id") or "")):
                prefix = str(b.get("label") or "").split(" · ")[0].strip() or ("Gemini CLI" if adapter_id == "gemini" else "Google")
                b.update(status=status, label=f"{prefix} · {label}", description=f"{note} ({how}).")
            buckets.append(b)
        q["buckets"] = buckets
        mq = {}
        for mid, m in (q.get("model_quota") or {}).items():
            m = dict(m or {})
            if not uses_google_key(mid) and not uses_google_key(str(m.get("group") or "")):
                mq[mid] = m
                continue
            st = m.get("status")
            if st in (None, "unknown", "free", "metered", "free-tier", "key-unknown"):
                m.update(status=status, note=note)
                if tier == "free":
                    m["auto_eligible"] = False  # never auto-pick a model that may train on prompts
                else:
                    m.pop("auto_eligible", None)
            mq[mid] = m
        q["model_quota"] = mq
        return q

    def live_reset(self, registry, adapter_id: str, model_id: str = "", override: str | None = None) -> str | None:
        """Ask the adapter's own usage report when its exhausted (or nearly spent, <=5% left)
        window resets (blocking; run in a thread). Prefers truly exhausted buckets (<=0.1% left),
        then near-exhausted buckets (<=5% left, e.g. Gemini App rejecting large prompts at 95%
        used). Returns None if nothing in the model's quota group is near its cap."""
        q = self._probe(registry, adapter_id, override)
        with self._lock:
            self._cache[adapter_id] = (time.monotonic(), q)
        mq = (q.get("model_quota") or {}).get(model_id or "") or {}
        rem = mq.get("remaining")
        now = _now_utc()
        if rem is not None and rem <= 0.001:
            t = parse_iso_dt(mq.get("reset_time"))
            if t and t > now:
                return t.isoformat()
        target_group = mq.get("quota_group") or self._quota_group_for(adapter_id, model_id)
        buckets = q.get("buckets") or []
        if target_group:
            scoped = [
                b for b in buckets
                if (b.get("quota_group") or "").lower() == target_group.lower()
            ]
            if scoped:
                buckets = scoped
            else:
                # Never cross-pollinate reset times from a different quota group (e.g. agy 3p vs gemini).
                return None
        for threshold in (0.001, 0.05):
            spent = [
                parse_iso_dt(b.get("reset_time")) for b in buckets
                if b.get("remaining") is not None and b["remaining"] <= threshold
            ]
            spent = [t for t in spent if t and t > now]
            if spent:
                return max(spent).isoformat()
        if rem is not None and rem <= 0.05:
            t = parse_iso_dt(mq.get("reset_time"))
            if t and t > now:
                return t.isoformat()
        return None

    def snapshot_all(
        self,
        registry,
        detected: list[dict],
        binary_overrides: dict | None = None,
        force: bool = False,
    ) -> dict[str, dict]:
        overrides = binary_overrides or {}
        now_mono = time.monotonic()
        out: dict[str, dict] = {}

        # Work out which adapters need a fresh probe, then probe them in parallel
        # (agy usage and Claude's /usage each take a few seconds).
        need: list[str] = []
        cached_map: dict[str, dict] = {}
        for d in detected:
            aid = d["id"]
            if not d.get("available"):
                continue
            adapter = registry.get(aid)
            ttl = float(getattr(adapter, "quota_ttl", PROBE_TTL_SECONDS) or PROBE_TTL_SECONDS)
            with self._lock:
                entry = self._cache.get(aid)
            if not force and entry and (now_mono - entry[0]) < ttl:
                cached_map[aid] = entry[1]
            else:
                need.append(aid)
        if need:
            with ThreadPoolExecutor(max_workers=max(1, len(need))) as pool:
                futs = {aid: pool.submit(self._probe, registry, aid, overrides.get(aid)) for aid in need}
                for aid, fut in futs.items():
                    q = fut.result()
                    q["adapter"] = aid
                    q["available"] = True
                    q.setdefault("checked_at", _now_utc().isoformat())
                    q.setdefault("buckets", [])
                    q.setdefault("model_quota", {})
                    with self._lock:
                        self._cache[aid] = (time.monotonic(), q)
                    cached_map[aid] = q

        events = self.read_events()
        for d in detected:
            aid = d["id"]
            if not d.get("available"):
                out[aid] = {
                    "adapter": aid,
                    "available": False,
                    "source": "unavailable",
                    "checked_at": _now_utc().isoformat(),
                    "plan": "",
                    "buckets": [],
                    "model_quota": {},
                }
                continue
            cached = cached_map.get(aid) or {"adapter": aid, "buckets": [], "model_quota": {}}
            merged = {
                **cached,
                "buckets": [dict(b) for b in cached.get("buckets", [])],
                "model_quota": {k: dict(v) for k, v in (cached.get("model_quota") or {}).items()},
            }
            # Refresh relative labels (cache may be minutes old)
            for b in merged["buckets"]:
                if b.get("reset_time"):
                    b["reset_eta"] = format_reset_eta(b["reset_time"])
                    b["reset_when"] = format_reset_when(b["reset_time"])
            for mq in merged["model_quota"].values():
                if mq.get("reset_time"):
                    mq["reset_eta"] = format_reset_eta(mq["reset_time"])
                    mq["reset_when"] = format_reset_when(mq["reset_time"])

            capped_models: list[tuple[str, dict, dict]] = []
            today_total_reqs = 0
            for m in d.get("models") or []:
                mid = str(m.get("id", ""))
                cd = self.active_cooldown(aid, mid)
                busy = bool(cd) and cd.get("kind") == "overloaded"
                st = self.stats_for(aid, mid, events)
                today_total_reqs += int((st.get("today") or {}).get("requests") or 0)
                if cd:
                    merged["model_quota"][mid] = {
                        **(merged["model_quota"].get(mid) or {}),
                        "group": f"{aid} (busy)" if busy else f"{aid} (cooldown)",
                        "remaining": 0.0,
                        "status": "busy" if busy else "exhausted",
                        "kind": cd.get("kind", "rate_limit"),
                        "reset_time": cd["reset_time"],
                        "reset_eta": cd.get("reset_eta") or format_reset_eta(cd["reset_time"]),
                        "reset_when": cd.get("reset_when") or format_reset_when(cd["reset_time"]),
                        "reason": cd["reason"],
                    }
                    capped_models.append((mid, cd, st))
                if st.get("today") or st.get("limits_30d"):
                    merged["model_quota"].setdefault(mid, {})["stats"] = st

            # Surface per-model capped/busy status in the Quota Board for adapters without
            # native usage windows (e.g. OpenCode free models while baselining limits).
            if aid == "opencode":
                for b in merged["buckets"]:
                    if b.get("id") == "opencode-zen" and today_total_reqs > 0:
                        b["label"] = f"Zen free models · {today_total_reqs} reqs today (baselining)"
                for mid, cd, st in capped_models:
                    short = mid.split("/", 1)[-1]
                    busy = cd.get("kind") == "overloaded"
                    reqs_today = int((st.get("today") or {}).get("requests") or 0)
                    state_lbl = "busy (overloaded)" if busy else "capped (baselining)"
                    note_parts = [cd.get("reason") or ("Provider busy" if busy else "Usage cap reached")]
                    if reqs_today:
                        note_parts.append(f"{reqs_today} reqs today before cap")
                    if not busy:
                        note_parts.append("recovery poller watching")
                    merged["buckets"].append({
                        "id": f"opencode-cap-{short}",
                        "group": "OpenCode · Zen",
                        "label": f"{short} · {state_lbl}",
                        "window": "runtime",
                        "remaining": 0.0,
                        "used_pct": 100.0,
                        "reset_time": cd.get("reset_time"),
                        "reset_eta": cd.get("reset_eta") or format_reset_eta(cd.get("reset_time")),
                        "reset_when": cd.get("reset_when") or format_reset_when(cd.get("reset_time")),
                        "status": "busy" if busy else "exhausted",
                        "description": " · ".join(note_parts),
                    })
            out[aid] = merged
        return out


# ---------------------------------------------------------------- ranking

def _harness_bonus(adapter_id: str, vendor: str, remaining: float | None, status: str) -> float:
    """Best harness for a model: pi-durable first, then native harness + live headroom.

    Healthy bonuses stay strictly below 1.0 so model family priority (FAMILIES) is never inverted.
    """
    bonus = HARNESS_AFFINITY.get(vendor, {}).get(adapter_id, 0.05)
    if remaining is not None:
        # Live headroom must always beat an unreported ("unknown") pool, which gets +0.06;
        # healthy headroom stays >= 0.066 and scales up to 0.10 at 100% remaining.
        bonus += 0.06 + 0.04 * max(0.0, min(1.0, remaining))
        if remaining <= 0.05:
            bonus -= 10.0
        elif remaining <= 0.15:
            bonus -= 3.0
    elif status == "free":
        bonus += 0.09  # costs nothing; prefer it when the model is otherwise equal
    elif status == "metered":
        bonus += 0.02  # works, but costs money per token
    elif status == "free-tier":
        bonus -= 4.0  # tiny daily limits: a last resort even when picked by hand
    elif status == "key-unknown":
        bonus -= 1.0  # an API key that may be free tier: don't rank it like a paid one
    else:
        bonus += 0.06  # usage not reported: neutral
    return bonus


def _fast_score(base: float, tier: str, effort: str) -> float:
    speed = {"fast": 40.0, "strong": 25.0, "flagship": 0.0}.get(tier, 10.0)
    speed += {"low": 8.0, "medium": 5.0, "default": 3.0}.get(effort, 0.0)
    return base * 0.35 + speed


def _option_pool_meta(adapter_id: str, model_id: str, vendor: str) -> tuple[str, str, str]:
    """Return (provider, pool_label, pill_label) so separate quota pools stay visibly distinct."""
    aid = (adapter_id or "").strip().lower()
    mid = (model_id or "").strip()
    if aid in ("pi", "pi-durable") and "/" in mid:
        prov = mid.split("/", 1)[0].strip().lower()
        if prov == "antigravity":
            if (vendor or "").lower() == "google":
                return prov, "Antigravity pool", f"{aid} · Antigravity"
            return prov, "Antigravity 3p pool", f"{aid} · Antigravity 3p"
        labels = {
            "gemini-app": ("Gemini App pool", f"{aid} · Gemini App"),
            "google": ("Google API key", f"{aid} · API key"),
            "anthropic": ("Anthropic", f"{aid} · Anthropic"),
            "github-copilot": ("Copilot", f"{aid} · Copilot"),
            "openai": ("OpenAI", f"{aid} · OpenAI"),
            "openrouter": ("OpenRouter", f"{aid} · OpenRouter"),
            "opencode": ("OpenCode", f"{aid} · OpenCode"),
        }
        pool, pill = labels.get(prov, (prov, f"{aid} · {prov}"))
        return prov, pool, pill
    if aid == "agy":
        if (vendor or "").lower() == "google":
            return "", "Antigravity pool", "agy · Antigravity"
        return "", "Antigravity 3p pool", "agy · 3p"
    return "", "", adapter_id


def rank_options(
    detected: list[dict],
    quotas: dict[str, dict],
    enabled_ids: list[str] | None = None,
    preference: str = "best",
    include_skipped: bool = False,
) -> tuple[list[dict], list[dict], list[dict]]:
    """Score every (adapter, model). Returns (eligible, exhausted, unauthenticated)."""
    avail = [d for d in detected if d.get("available")]
    if enabled_ids:
        filtered = [d for d in avail if d["id"] in enabled_ids]
        if filtered:
            avail = filtered

    eligible: list[dict] = []
    exhausted: list[dict] = []
    unauth: list[dict] = []
    for d in avail:
        aid = d["id"]
        q = quotas.get(aid) or {}
        auth_ready = q.get("auth_ready") is not False
        m_quotas = q.get("model_quota") or {}
        adapter_status = q.get("default_status")  # e.g. "metered" / "unknown"
        for m in d.get("models") or []:
            mid = str(m.get("id", ""))
            label = str(m.get("label") or mid or "(default)")
            mq = m_quotas.get(mid) or {}
            billing = str(m.get("billing") or mq.get("billing") or "")
            # Adapters can veto auto-selection per model (e.g. free models that may train on prompts).
            auto_ok = (
                is_auto_eligible(mid)
                and mq.get("auto_eligible") is not False
                and billing != "usage_credits"
            )
            if not auto_ok and not include_skipped:
                continue
            p = parse_model(aid, mid, label)
            rem = mq.get("remaining")
            status = mq.get("status") or (classify_remaining(rem) if rem is not None else (adapter_status or "unknown"))
            if rem is not None and rem <= 0.001 and status != "busy":
                status = "exhausted"
            if not auth_ready:
                status = "unauthenticated"
            reset_time = mq.get("reset_time")

            base = float(p["base_score"]) + EFFORT_ADJ.get(p["effort"], -1.0)
            if preference == "fast":
                base = _fast_score(float(p["base_score"]), p["tier"], p["effort"])
            score = base + _harness_bonus(aid, p["vendor"], rem, status)
            prov, pool_label, pill_label = _option_pool_meta(aid, mid, p["vendor"])

            item = {
                "adapter": aid,
                "adapter_name": d.get("display_name", aid),
                "harness": HARNESS_NAMES.get(aid, d.get("display_name", aid)),
                "provider": prov,
                "pool_label": pool_label,
                "pill_label": pill_label,
                "model": mid,
                "label": label,
                "family": p["family"],
                "family_label": p["family_label"],
                "effort": p["effort"],
                "effort_label": EFFORT_LABELS.get(p["effort"], p["effort"].title()),
                "tier": p["tier"],
                "vendor": p["vendor"],
                "score": round(score, 2),
                "status": status,
                "remaining": rem,
                "five_hour": mq.get("five_hour"),
                "weekly": mq.get("weekly"),
                "windows": mq.get("windows") or [],
                "reset_time": reset_time,
                "reset_eta": mq.get("reset_eta") or format_reset_eta(reset_time),
                "reset_when": mq.get("reset_when") or format_reset_when(reset_time),
                "limiting": mq.get("limiting") or "",
                "note": mq.get("note") or q.get("note") or ("billed on usage credits" if billing == "usage_credits" else ""),
                "quota_source": q.get("source", "runtime"),
                "section": m.get("section") or "",
                "billing": billing,
                "auto_eligible": auto_ok,
                # The adapter itself forbids automatic use (e.g. a free model that may train on prompts).
                "adapter_veto": mq.get("auto_eligible") is False,
                "stats": mq.get("stats") or {},
            }
            if status == "unauthenticated":
                item["note"] = q.get("auth_error") or "Sign-in needed"
                unauth.append(item)
            elif status in ("exhausted", "busy"):
                exhausted.append(item)
            else:
                eligible.append(item)

    key = lambda x: (-x["score"], x["adapter"], x["model"])  # noqa: E731
    eligible.sort(key=key)
    exhausted.sort(key=key)
    unauth.sort(key=key)
    return eligible, exhausted, unauth


def rank_every_option(detected: list[dict], quotas: dict[str, dict], enabled_ids: list[str] | None = None) -> list[dict]:
    """Every model, usable ones first. For resolve_combo and pick_fallback, which skip the unusable
    ones themselves and can then say why ("exhausted until 10:20 PM") instead of "not available"."""
    eligible, exhausted, unauth = rank_options(detected, quotas, enabled_ids, include_skipped=True)
    return eligible + exhausted + unauth


# Quota fallback: which stand-in may carry on a job when its agent is out of quota.
# Knowledge work (the wiki, skills, citations) is held to the accuracy-first rule, so only
# flagship/strong models; code can go to any capable model. Never: a model its adapter vetoes
# (may train on prompts), a free-tier or unknown-tier API key, or anything already limited.
FALLBACK_MIN_TIERS = {"knowledge": ("flagship", "strong"), "general": ("flagship", "strong"), "code": ("flagship", "strong", "fast")}
FALLBACK_BLOCKED_STATUS = ("exhausted", "busy", "unauthenticated", "free-tier", "key-unknown")

CODE_EXT = (".py", ".js", ".mjs", ".ts", ".tsx", ".jsx", ".go", ".c", ".h", ".rs", ".sh", ".css", ".html", ".json", ".toml", ".yml", ".yaml", ".sql", ".java", ".kt", ".swift", ".rb", ".php")
KNOWLEDGE_DIRS = ("wiki/", "skills/", "core/skills/", "core/conventions/")


def classify_task(paths: list[str], is_kb_workspace: bool) -> str:
    """code | knowledge | general, from the files the job touched (zero tokens)."""
    code = sum(1 for p in paths if p.lower().endswith(CODE_EXT))
    know = sum(1 for p in paths if p.lower().endswith(".md") and any(d in p for d in KNOWLEDGE_DIRS))
    if code and code >= know:
        return "code"
    if know or is_kb_workspace:
        return "knowledge"
    return "general" if not paths else "code"


def is_option_eligible(
    option: dict,
    *,
    allow_usage_credits: bool = False,
    exclude: set[tuple[str, str]] | None = None,
    cooled=None,
    tiers: tuple[str, ...] | None = None,
) -> tuple[bool, str]:
    """Single shared eligibility gate for both routing combos and quota fallback.

    Returns (eligible, reason). Never silently falls back to usage-credit models
    (e.g. Claude Fable), adapter-vetoed models, exhausted/busy/unauthenticated
    entries, or models under an active cooldown.
    """
    aid = str(option.get("adapter") or "")
    mid = str(option.get("model") or "")
    if exclude:
        if (aid, mid) in exclude or (aid, "*") in exclude:
            return False, "excluded (current or failed adapter)"
    if option.get("adapter_veto"):
        return False, "adapter veto (may train on prompts)"
    billing = str(option.get("billing") or "")
    if billing == "usage_credits" and not allow_usage_credits:
        return False, "billed on usage credits (disabled for auto/fallback)"
    if not allow_usage_credits and option.get("auto_eligible") is False:
        return False, "not auto-eligible"
    status = str(option.get("status") or "unknown")
    if status in FALLBACK_BLOCKED_STATUS:
        when = option.get("reset_when") or option.get("reset_eta") or ""
        return False, f"status is {status}" + (f" until {when}" if when else "")
    rem = option.get("remaining")
    if rem is not None and rem <= 0.001:
        return False, "0% quota remaining"
    if cooled and cooled(aid, mid):
        return False, "active cooldown"
    if tiers is not None and option.get("tier") not in tiers:
        return False, f"tier {option.get('tier') or 'unknown'} not allowed for task"
    return True, "eligible"


def pick_fallback(options: list[dict], task_kind: str, exclude: set[tuple[str, str]], cooled=lambda a, m: False) -> dict | None:
    """Best stand-in from rank_options(include_skipped=True) output, or None."""
    tiers = FALLBACK_MIN_TIERS.get(task_kind, FALLBACK_MIN_TIERS["general"])
    for o in options:  # already best-first
        ok, _ = is_option_eligible(
            o,
            allow_usage_credits=False,
            exclude=exclude,
            cooled=cooled,
            tiers=tiers,
        )
        if ok:
            return o
    return None


def _measured_text(st: dict) -> str:
    """What the harness has measured itself for a model with no reported window (OpenCode free)."""
    parts = []
    today = st.get("today") or {}
    if today.get("requests"):
        parts.append(f"{today['requests']} requests today")
    if st.get("median_requests_before_limit"):
        parts.append(f"limited after ~{round(st['median_requests_before_limit'])}")
    if st.get("median_recovery_min"):
        parts.append(f"back after ~{st['median_recovery_min']:g} min")
    elif st.get("limits_30d"):
        parts.append(f"{st['limits_30d']} limits in 30 days")
    return " · ".join(parts)


def describe_option(o: dict) -> str:
    """Honest one-line usage description for an option."""
    st = o.get("status")
    if st == "busy":
        when = o.get("reset_when") or o.get("reset_eta") or "shortly"
        return f"provider busy (overloaded), trying again {when}"
    if st == "exhausted":
        when = o.get("reset_when") or o.get("reset_eta") or "later"
        lim = f" {o['limiting']}" if o.get("limiting") else ""
        return f"out of{lim} usage until {when}"
    if st == "unauthenticated":
        return o.get("note") or "sign-in needed"
    if st == "free-tier":
        return "free-tier API key (small daily limits, never auto-picked)"
    if st == "key-unknown":
        return "API key, tier unknown (set Free or Paid in Settings)"
    if o.get("billing") == "usage_credits":
        return "billed on usage credits"
    if st == "metered":
        return "pay-as-you-go API key (no usage window)"
    measured = _measured_text(o.get("stats") or {})
    if st == "free":
        return "free — no published cap" + (f" · {measured}" if measured else "")
    if o.get("remaining") is None:
        return measured or "usage not reported by this harness"
    parts = []
    if o.get("five_hour") is not None:
        parts.append(f"5h {round(o['five_hour'] * 100)}%")
    if o.get("weekly") is not None:
        parts.append(f"week {round(o['weekly'] * 100)}%")
    return " · ".join(parts) + " left" if parts else f"{round(o['remaining'] * 100)}% left"


def recommend_best(
    detected: list[dict],
    quotas: dict[str, dict],
    enabled_ids: list[str] | None = None,
    preference: str = "best",
) -> dict:
    """Pick the best (model, harness): strongest family with headroom, then its best harness.

    Defaults to Claude Opus 5.6 (High) when any harness has headroom for it.
    """
    eligible, exhausted, unauth = rank_options(detected, quotas, enabled_ids, preference)

    if not eligible:
        if exhausted:
            fb = exhausted[0]
            soonest = min(exhausted, key=lambda x: x.get("reset_time") or "9999")
            return {
                **fb,
                "status": "exhausted",
                "reason": (
                    f"Every tracked window is used up. Soonest reset: {soonest['family_label']} via "
                    f"{soonest['harness']} {soonest.get('reset_when') or soonest.get('reset_eta') or 'soon'}."
                ),
                "skipped": [_skip_entry(e) for e in exhausted[:6]],
                "alternatives": [],
            }
        avail = [d for d in detected if d.get("available")]
        return {
            "adapter": avail[0]["id"] if avail else "agy",
            "model": "",
            "label": "Default",
            "family_label": "Default",
            "harness": HARNESS_NAMES.get(avail[0]["id"], "Antigravity") if avail else "Antigravity",
            "adapter_name": avail[0].get("display_name", "Antigravity") if avail else "Antigravity",
            "tier": "default",
            "status": "unknown",
            "remaining": None,
            "reset_time": None,
            "reset_eta": "",
            "reason": "No model metadata detected; using the default harness.",
            "skipped": [],
            "alternatives": [],
        }

    best = eligible[0]
    # Stronger models (or the same model on another harness) that were skipped, and why
    skipped = [
        e for e in exhausted + unauth
        if e["family"] == best["family"] or e["score"] >= best["score"] - 1
    ]
    usage = describe_option(best)
    if skipped:
        s0 = skipped[0]
        reason = (
            f"{s0['family_label']} via {s0['harness']} is {describe_option(s0)}, so using "
            f"{best['family_label']} ({best['effort_label']}) via {best['harness']}: {usage}."
        )
    else:
        reason = f"{best['family_label']} ({best['effort_label']}) via {best['harness']}: {usage}."

    alts: list[dict] = []
    seen: set[str] = {best["family"]}
    for cand in eligible[1:]:
        if cand["family"] in seen:
            continue
        seen.add(cand["family"])
        alts.append(cand)
        if len(alts) >= 4:
            break

    return {
        **best,
        "reason": reason,
        "usage_text": usage,
        "skipped": [_skip_entry(e) for e in skipped[:4]],
        "skipped_exhausted": skipped[:4],  # back-compat
        "alternatives": alts,
    }


def _skip_entry(e: dict) -> dict:
    return {
        "adapter": e["adapter"],
        "harness": e["harness"],
        "model": e["model"],
        "family_label": e["family_label"],
        "status": e["status"],
        "text": describe_option(e),
        "reset_time": e.get("reset_time"),
        "reset_when": e.get("reset_when", ""),
    }


def best_harness_for(
    detected: list[dict],
    quotas: dict[str, dict],
    family: str,
    effort: str | None = None,
    enabled_ids: list[str] | None = None,
) -> dict | None:
    """Best (adapter, model) for a given model family (+ optional effort)."""
    eligible, exhausted, unauth = rank_options(detected, quotas, enabled_ids, include_skipped=True)
    for pool in (eligible, exhausted, unauth):
        hits = [o for o in pool if o["family"] == family and (not effort or o["effort"] == effort)]
        if hits:
            return hits[0]
    return None


def build_catalog(
    detected: list[dict],
    quotas: dict[str, dict],
    enabled_ids: list[str] | None = None,
) -> list[dict]:
    """Model-first catalog: one entry per (model family, harness, provider) with every effort it runs.

    Splitting by (harness, provider) keeps separate quota pools clearly pickable and prevents
    multi-provider harnesses like `pi-durable` from collapsing `gemini-app/*` (Gemini App pool)
    with `google/*` (Google API key) or `anthropic/*` with `github-copilot/*` onto one card.
    """
    eligible, exhausted, unauth = rank_options(detected, quotas, enabled_ids, include_skipped=True)
    cards: dict[tuple[str, str, str], dict] = {}
    for o in eligible + exhausted + unauth:
        key = (o["family"], o["adapter"], o.get("provider") or "")
        f = cards.setdefault(key, {
            "family": o["family"],
            "label": o["family_label"],
            "adapter": o["adapter"],
            "harness": o["harness"],
            "provider": o.get("provider") or "",
            "pool_label": o.get("pool_label") or "",
            "pill_label": o.get("pill_label") or o["adapter"],
            "vendor": o["vendor"],
            "tier": o["tier"],
            "auto_eligible": o["auto_eligible"],
            "options": [],
        })
        f["options"].append({
            k: o[k] for k in (
                "adapter", "harness", "provider", "pool_label", "pill_label",
                "model", "label", "effort", "effort_label", "score", "status",
                "remaining", "five_hour", "weekly", "reset_time", "reset_eta", "reset_when", "limiting",
                "note", "quota_source", "section", "billing", "stats",
            )
        } | {"usage_text": describe_option(o), "asks_first": o["adapter_veto"]})

    out = []
    for f in cards.values():
        opts = f["options"]
        live = [o for o in opts if o["status"] not in ("exhausted", "busy", "unauthenticated")]
        best = max(live or opts, key=lambda o: o["score"])
        efforts = sorted({o["effort"] for o in opts}, key=lambda e: (EFFORT_ORDER + ("default",)).index(e)
                         if e in EFFORT_ORDER + ("default",) else 99)
        f.update({
            "best": {"adapter": best["adapter"], "model": best["model"], "effort": best["effort"]},
            "status": best["status"],
            "usage_text": best["usage_text"],
            "section": best.get("section") or "",
            "billing": best.get("billing") or "",
            "efforts": efforts,
            "harnesses": [f["adapter"]],
            "rank": max(o["score"] for o in opts),
        })
        out.append(f)
    fam_rank: dict[str, float] = {}
    for f in out:
        fam_rank[f["family"]] = max(fam_rank.get(f["family"], float("-inf")), f["rank"])
    out.sort(key=lambda f: (
        not f["auto_eligible"],
        f["status"] in ("exhausted", "busy", "unauthenticated"),
        -fam_rank[f["family"]],
        -f["rank"],
        f["family"],
        f["adapter"],
    ))
    return out
