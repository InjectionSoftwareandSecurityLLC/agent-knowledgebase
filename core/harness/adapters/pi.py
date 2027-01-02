"""Pi coding-agent (`pi`) adapter using structured JSON-RPC (`pi --mode rpc`).

Discovers `pi`, reads enabled/default providers and models from
`~/.pi/agent/settings.json`, custom providers from `models.json`, and built-in
models for signed-in providers from `auth.json` / `pi --list-models`, persists
session continuity via `--session-dir` + `--session <path>` (mode 700), restricts
tools to read-only (`read,grep,find,ls`) in Plan mode, and streams events over JSONL RPC
(usage is summed from each assistant `message_end`).
"""
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import AsyncIterator

from ..config import ensure_private_dir
from ..quota import EFFORT_LABELS
from .base import (
    CLAIMS_SCRIPT,
    KB_CLI_SCRIPT,
    MAX_STEP_OUTPUT,
    MODEL_EFFORT_LEVELS,
    STREAM_LIMIT,
    TOOL_GUARD_SCRIPT,
    _clip,
    track_process,
    BaseAdapter,
    PushGuardEnv,
    RunRequest,
    StreamEvent,
    build_effective_prompt,
    drain_stderr,
    safe_cli_token,
    split_model_effort,
    tool_result_text,
    tool_step,
    watch_cancel_with_kill,
)


def _extract_pi_result_text(result_obj) -> str:
    """Extract displayable text from a Pi RPC tool result or partialResult payload."""
    if isinstance(result_obj, dict):
        txt = tool_result_text(result_obj.get("content"))
        if txt:
            return txt
        for k in ("output", "text", "error", "message"):
            if result_obj.get(k):
                return str(result_obj[k])
        details = result_obj.get("details")
        if isinstance(details, dict) and details:
            return json.dumps(details, indent=2, default=str)
        return ""
    return tool_result_text(result_obj)

PI_KB_EXTENSION = str(Path(__file__).resolve().parent.parent / "pi_package" / "extensions" / "kb-tools.mjs")

FALLBACK_MODELS = [
    {"id": "google/gemini-4-hydrogen", "label": "google/gemini-4-hydrogen"},
    {"id": "google/gemini-flash-latest", "label": "google/gemini-flash-latest"},
]


def _find_binary(override: str | None = None) -> str | None:
    if override and os.path.isfile(override) and os.access(override, os.X_OK):
        return override
    found = shutil.which("pi")
    if found:
        return found
    for c in (Path("/opt/homebrew/bin/pi"), Path("/usr/local/bin/pi"), Path.home() / ".local" / "bin" / "pi"):
        if c.is_file() and os.access(str(c), os.X_OK):
            return str(c)
    return None


_PI_MODELS_CACHE: dict[str, object] = {"key": None, "ts": 0.0, "models": []}
_PI_MODELS_CACHE_TTL = 60.0
_COPILOT_LIVE_CACHE: dict[str, object] = {"ts": 0.0, "ids": None, "meta": {}}
_COPILOT_LIVE_TTL = 300.0
_COPILOT_USER_CACHE: dict[str, object] = {"ts": 0.0, "data": None, "plan_key": None}
_COPILOT_USER_TTL = 60.0
_COPILOT_TOKEN_CACHE: dict[str, object] = {"token": "", "expires": 0.0, "api_base": ""}
_UNAVAIL_TTL = 86400.0
_COPILOT_INCLUDED_MODELS = frozenset({"gpt-4o", "gpt-4.1", "gpt-5-mini", "raptor-mini"})
_COPILOT_PLAN_LABELS = {
    "individual_max": "Copilot Pro+",
    "individual_pro": "Copilot Pro",
    "individual": "Copilot Pro",
    "free": "Copilot Free",
    "free_limited_copilot": "Copilot Free",
    "business": "Copilot Business",
    "enterprise": "Copilot Enterprise",
}


def _unavail_path() -> Path:
    base = Path(os.environ.get("KB_HARNESS_CONFIG_DIR") or (Path.home() / ".config" / "kb-harness"))
    return base / "pi_unavailable_models.json"


def _load_unavailable_models() -> set[str]:
    p = _unavail_path()
    if not p.is_file():
        return set()
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        now = time.time()
        return {k for k, ts in data.items() if isinstance(ts, (int, float)) and (now - ts) < _UNAVAIL_TTL}
    except Exception:
        return set()


def _mark_model_unavailable(model_id: str) -> None:
    mid = (model_id or "").strip()
    if not mid:
        return
    p = _unavail_path()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        cur = {}
        if p.is_file():
            cur = json.loads(p.read_text(encoding="utf-8"))
            if not isinstance(cur, dict):
                cur = {}
        cur[mid] = time.time()
        p.write_text(json.dumps(cur, indent=2) + "\n", encoding="utf-8")
    except Exception:
        pass
    _PI_MODELS_CACHE["ts"] = 0.0


def _invalidate_copilot_caches() -> None:
    _COPILOT_LIVE_CACHE.update({"ts": 0.0, "ids": None, "meta": {}})
    _COPILOT_TOKEN_CACHE.update({"token": "", "expires": 0.0, "api_base": ""})
    _PI_MODELS_CACHE["ts"] = 0.0


def _read_copilot_auth(agent_dir: Path) -> dict:
    auth_p = agent_dir / "auth.json"
    if not auth_p.is_file():
        return {}
    try:
        auth = json.loads(auth_p.read_text(encoding="utf-8"))
        cop = auth.get("github-copilot")
        return cop if isinstance(cop, dict) else {}
    except Exception:
        return {}


def _copilot_api_token(agent_dir: Path, *, force_refresh: bool = False) -> tuple[str, str]:
    """Return (api_token, api_base_url) for GitHub Copilot, refreshing via GitHub OAuth if expired."""
    now = time.time()
    if not force_refresh:
        cached_tok = str(_COPILOT_TOKEN_CACHE.get("token") or "")
        cached_exp = float(_COPILOT_TOKEN_CACHE.get("expires") or 0.0)
        if cached_tok and cached_exp > now + 60.0:
            return cached_tok, str(_COPILOT_TOKEN_CACHE.get("api_base") or "")

    cop = _read_copilot_auth(agent_dir)
    if not cop:
        return "", ""

    access = str(cop.get("access") or "")
    expires_raw = cop.get("expires")
    exp_s = (float(expires_raw) / 1000.0) if isinstance(expires_raw, (int, float)) and expires_raw > 1e11 else float(expires_raw or 0.0)
    if not force_refresh and access and (exp_s == 0.0 or exp_s > now + 60.0):
        return access, ""

    refresh = str(cop.get("refresh") or "")
    if refresh:
        try:
            req = urllib.request.Request(
                "https://api.github.com/copilot_internal/v2/token",
                headers={
                    "Authorization": f"token {refresh}",
                    "Accept": "application/json",
                    "User-Agent": "kb-harness",
                    "Editor-Version": "vscode/1.99.0",
                },
            )
            with urllib.request.urlopen(req, timeout=6) as r:
                data = json.loads(r.read().decode("utf-8"))
                tok = str(data.get("token") or "")
                exp = float(data.get("expires_at") or (now + 1500.0))
                base = str(((data.get("endpoints") or {}).get("api")) or "").rstrip("/")
                if tok:
                    _COPILOT_TOKEN_CACHE.update({"token": tok, "expires": exp, "api_base": base})
                    return tok, base
        except Exception:
            pass
    return access, ""


def _copilot_user_info(agent_dir: Path, *, force: bool = False) -> dict | None:
    """Query GitHub's /copilot_internal/user for live plan and quota snapshots.

    Automatically invalidates cached Copilot models whenever the subscription plan or SKU changes
    (for example, when a paid subscription expires and drops to free tier).
    """
    now = time.monotonic()
    if not force and _COPILOT_USER_CACHE.get("data") is not None and (now - float(_COPILOT_USER_CACHE.get("ts") or 0.0)) < _COPILOT_USER_TTL:
        return dict(_COPILOT_USER_CACHE["data"])  # type: ignore[arg-type]
    cop = _read_copilot_auth(agent_dir)
    refresh = str(cop.get("refresh") or "")
    if not refresh:
        return None
    try:
        req = urllib.request.Request(
            "https://api.github.com/copilot_internal/user",
            headers={
                "Authorization": f"token {refresh}",
                "Accept": "application/json",
                "User-Agent": "kb-harness",
            },
        )
        with urllib.request.urlopen(req, timeout=6) as r:
            data = json.loads(r.read().decode("utf-8"))
        if isinstance(data, dict):
            plan_key = (data.get("copilot_plan"), data.get("access_type_sku"), data.get("chat_enabled"))
            prev_key = _COPILOT_USER_CACHE.get("plan_key")
            if prev_key is not None and prev_key != plan_key:
                _invalidate_copilot_caches()
            _COPILOT_USER_CACHE.update({"ts": now, "data": data, "plan_key": plan_key})
            return dict(data)
    except Exception:
        pass
    return None


def _live_copilot_models(agent_dir: Path, *, force: bool = False) -> set[str] | None:
    """Query GitHub Copilot's live /models endpoint so deprecated, disabled, or out-of-plan models are excluded."""
    user = _copilot_user_info(agent_dir, force=force)
    if isinstance(user, dict) and user.get("chat_enabled") is False:
        _COPILOT_LIVE_CACHE.update({"ts": time.monotonic(), "ids": set(), "meta": {}})
        return set()

    now = time.monotonic()
    if not force and _COPILOT_LIVE_CACHE.get("ids") is not None and (now - float(_COPILOT_LIVE_CACHE.get("ts") or 0.0)) < _COPILOT_LIVE_TTL:
        return set(_COPILOT_LIVE_CACHE["ids"])  # type: ignore[arg-type]

    for refresh_try in (False, True):
        tok, api_base = _copilot_api_token(agent_dir, force_refresh=refresh_try)
        if not tok:
            return None
        bases = [b for b in (api_base, "https://api.individual.githubcopilot.com", "https://api.githubcopilot.com") if b]
        seen_bases: set[str] = set()
        got_auth_err = False
        for base in bases:
            if base in seen_bases:
                continue
            seen_bases.add(base)
            try:
                req = urllib.request.Request(
                    f"{base}/models",
                    headers={
                        "Authorization": f"Bearer {tok}",
                        "Copilot-Integration-Id": "vscode-chat",
                        "Editor-Version": "vscode/1.99.0",
                        "Accept": "application/json",
                    },
                )
                with urllib.request.urlopen(req, timeout=6) as r:
                    data = json.loads(r.read().decode("utf-8"))
                    items = data.get("data") or []
                    enabled: set[str] = set()
                    meta: dict[str, dict] = {}
                    for m in items:
                        if not isinstance(m, dict) or not m.get("id"):
                            continue
                        if not m.get("model_picker_enabled"):
                            continue
                        if (m.get("capabilities") or {}).get("type") != "chat":
                            continue
                        pol = m.get("policy")
                        if isinstance(pol, dict) and str(pol.get("state") or "").lower() == "disabled":
                            continue
                        mid = str(m["id"])
                        enabled.add(mid)
                        meta[mid] = {
                            "name": m.get("name") or mid,
                            "vendor": m.get("vendor") or "",
                            "category": m.get("model_picker_category") or "",
                            "billing": m.get("billing"),
                        }
                    if enabled or items:
                        _COPILOT_LIVE_CACHE.update({"ts": now, "ids": enabled, "meta": meta})
                        return set(enabled)
            except urllib.error.HTTPError as exc:
                if exc.code in (401, 403):
                    got_auth_err = True
                continue
            except Exception:
                continue
        if not got_auth_err:
            break
    return None


def _is_copilot_premium_model(mid: str) -> bool:
    meta = (_COPILOT_LIVE_CACHE.get("meta") or {}).get(mid)  # type: ignore[union-attr]
    if isinstance(meta, dict) and isinstance(meta.get("billing"), dict) and "is_premium" in meta["billing"]:
        return bool(meta["billing"]["is_premium"])
    return mid.lower() not in _COPILOT_INCLUDED_MODELS


def _build_copilot_quota(agent_dir: Path, models: list[dict]) -> tuple[list[dict], dict[str, dict], str] | None:
    """Build live Quota Board buckets and per-model quota entries for github-copilot."""
    from ..quota import classify_remaining, format_reset_eta, format_reset_when

    u = _copilot_user_info(agent_dir, force=True)
    if not isinstance(u, dict):
        return None

    raw_plan = str(u.get("copilot_plan") or u.get("access_type_sku") or "copilot").strip()
    plan_label = _COPILOT_PLAN_LABELS.get(raw_plan.lower(), raw_plan.replace("_", " ").title())
    reset_iso = u.get("quota_reset_date_utc") or (
        f"{u['quota_reset_date']}T00:00:00Z" if u.get("quota_reset_date") else None
    )
    reset_eta = format_reset_eta(reset_iso) if reset_iso else ""
    reset_when = format_reset_when(reset_iso) if reset_iso else ""
    snaps = u.get("quota_snapshots") or {}
    chat_snap = snaps.get("chat") if isinstance(snaps.get("chat"), dict) else {}
    prem_snap = snaps.get("premium_interactions") if isinstance(snaps.get("premium_interactions"), dict) else {}

    buckets: list[dict] = []
    model_quota: dict[str, dict] = {}

    chat_unlimited = bool(chat_snap.get("unlimited"))
    chat_pct = chat_snap.get("percent_remaining")
    chat_rem_frac = 1.0 if chat_unlimited else (
        max(0.0, min(1.0, float(chat_pct) / 100.0)) if isinstance(chat_pct, (int, float)) else None
    )
    chat_status = "ok" if chat_unlimited else classify_remaining(chat_rem_frac)
    if chat_unlimited:
        chat_label = f"GitHub Copilot · Included chat ({plan_label}, unlimited)"
        chat_desc = f"Plan: {plan_label} · included 0x chat models have unlimited usage."
    else:
        c_ent = int(chat_snap.get("entitlement") or 0)
        c_rem = int(chat_snap.get("remaining") or 0)
        pct_txt = f"{float(chat_pct):.0f}% left" if isinstance(chat_pct, (int, float)) else "quota active"
        chat_label = (
            f"GitHub Copilot · Chat ({max(0, c_rem)}/{c_ent} left)"
            if c_ent > 0
            else f"GitHub Copilot · Chat ({plan_label} · {pct_txt})"
        )
        chat_desc = f"Plan: {plan_label} · resets {reset_when or reset_iso or 'monthly'}."

    buckets.append({
        "id": "pi-github-copilot-chat",
        "group": "Pi · github-copilot",
        "label": chat_label,
        "window": "monthly",
        "remaining": chat_rem_frac,
        "reset_time": None if chat_unlimited else reset_iso,
        "reset_eta": "" if chat_unlimited else reset_eta,
        "reset_when": "" if chat_unlimited else reset_when,
        "status": chat_status,
        "description": chat_desc,
    })

    prem_rem_frac: float | None = None
    prem_status = chat_status
    prem_note = chat_desc
    has_prem_bucket = bool(prem_snap) and (
        not bool(prem_snap.get("unlimited")) or int(prem_snap.get("entitlement") or 0) > 0
    )
    if has_prem_bucket:
        p_unlimited = bool(prem_snap.get("unlimited"))
        p_pct = prem_snap.get("percent_remaining")
        p_ent = int(prem_snap.get("entitlement") or 0)
        p_used = int(prem_snap.get("credits_used") or 0)
        if p_used == 0 and p_ent > 0 and isinstance(prem_snap.get("remaining"), (int, float)):
            p_used = max(0, p_ent - int(prem_snap["remaining"]))
        p_overage = bool(prem_snap.get("overage_permitted"))
        prem_rem_frac = 1.0 if p_unlimited else (
            max(0.0, min(1.0, float(p_pct) / 100.0)) if isinstance(p_pct, (int, float)) else None
        )
        if p_unlimited:
            prem_status = "ok"
        elif prem_rem_frac is not None and prem_rem_frac <= 0.001 and p_overage:
            prem_status = "low"
        else:
            prem_status = classify_remaining(prem_rem_frac)
        if p_ent > 0:
            prem_label = f"GitHub Copilot · Premium ({p_used:,}/{p_ent:,} used)"
        elif isinstance(p_pct, (int, float)):
            prem_label = f"GitHub Copilot · Premium ({float(p_pct):.0f}% left)"
        else:
            prem_label = f"GitHub Copilot · Premium ({plan_label})"
        overage_txt = "overage enabled" if p_overage else "overage disabled"
        prem_desc = f"Plan: {plan_label} · {overage_txt}" + (f" · resets {reset_when}" if reset_when else "") + "."
        prem_note = (
            f"Copilot premium quota exhausted ({p_used:,}/{p_ent:,}); resets {reset_when or reset_iso or 'next cycle'}"
            if prem_status == "exhausted"
            else prem_desc
        )
        buckets.append({
            "id": "pi-github-copilot-premium",
            "group": "Pi · github-copilot (premium)",
            "label": prem_label,
            "window": "monthly",
            "remaining": prem_rem_frac,
            "reset_time": reset_iso,
            "reset_eta": reset_eta,
            "reset_when": reset_when,
            "status": prem_status,
            "description": prem_desc,
        })

    for m in models:
        full_id = str(m.get("id") or "")
        if not full_id.startswith("github-copilot/"):
            continue
        short_id = full_id.split("/", 1)[1]
        base_short_id, _effort = split_model_effort(short_id)
        is_prem = has_prem_bucket and chat_unlimited and _is_copilot_premium_model(base_short_id)
        if is_prem:
            model_quota[full_id] = {
                "group": "Pi · github-copilot (premium)",
                "remaining": prem_rem_frac,
                "status": prem_status,
                "reset_time": reset_iso,
                "reset_eta": reset_eta,
                "reset_when": reset_when,
                "note": prem_note,
            }
        else:
            model_quota[full_id] = {
                "group": "Pi · github-copilot",
                "remaining": chat_rem_frac,
                "status": chat_status,
                "reset_time": None if chat_unlimited else reset_iso,
                "reset_eta": "" if chat_unlimited else reset_eta,
                "reset_when": "" if chat_unlimited else reset_when,
                "note": "included 0x model (unlimited)" if chat_unlimited else chat_desc,
            }
    return buckets, model_quota, plan_label


def _pi_agent_dir() -> Path:
    return Path(os.environ.get("PI_CODING_AGENT_DIR", Path.home() / ".pi" / "agent"))


def _pi_auth_types(agent_dir: Path) -> dict[str, str]:
    """Provider -> credential type from Pi's auth.json (values are never exposed)."""
    auth_p = agent_dir / "auth.json"
    if not auth_p.is_file():
        return {}
    try:
        data = json.loads(auth_p.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {}
        out: dict[str, str] = {}
        for prov, cred in data.items():
            if isinstance(cred, dict):
                out[str(prov)] = str(cred.get("type") or "configured")
        return out
    except Exception:
        return {}


def _parse_pi_list_models(output: str) -> list[tuple[str, str, bool]]:
    """Parse `pi --list-models` rows: provider, model, context, max-out, thinking, images."""
    rows: list[tuple[str, str, bool]] = []
    for raw in output.splitlines():
        parts = raw.split()
        if len(parts) < 2:
            continue
        prov, mid = parts[0], parts[1]
        if prov == "provider" and mid == "model":
            continue
        if prov.startswith("-") or not prov or not mid:
            continue
        thinking = len(parts) >= 5 and parts[4].lower() == "yes"
        rows.append((prov, mid, thinking))
    return rows


def _discover_pi_models(binary: str | None = None) -> list[dict]:
    agent_dir = _pi_agent_dir()
    cache_key = str(agent_dir)
    now = time.monotonic()
    if _PI_MODELS_CACHE.get("key") == cache_key:
        cached = _PI_MODELS_CACHE.get("models")
        if isinstance(cached, list) and cached and (now - float(_PI_MODELS_CACHE.get("ts") or 0.0)) < _PI_MODELS_CACHE_TTL:
            return list(cached)

    models: list[dict] = []
    seen: set[str] = set()
    thinking_ids: set[str] = set()

    def short_from_id(full_id: str) -> str:
        return full_id.split("/", 1)[-1]

    def add(full_id: str, label: str | None = None, short_label: str | None = None) -> None:
        base_id, _effort = split_model_effort(full_id)
        if base_id and base_id not in seen:
            seen.add(base_id)
            models.append({
                "id": base_id,
                "label": label or base_id,
                "short_label": short_label or short_from_id(base_id),
            })

    configured_providers: set[str] = set()
    settings_p = agent_dir / "settings.json"
    if settings_p.is_file():
        try:
            d = json.loads(settings_p.read_text(encoding="utf-8"))
            for m in d.get("enabledModels", []):
                if isinstance(m, str):
                    add(m)
                    if "/" in m:
                        configured_providers.add(m.split("/", 1)[0])
            default_provider = str(d.get("defaultProvider") or "").strip()
            default_model = str(d.get("defaultModel") or "").strip()
            if default_model:
                if default_provider:
                    add(f"{default_provider}/{default_model}")
                    configured_providers.add(default_provider)
                elif "/" in default_model:
                    add(default_model)
                    configured_providers.add(default_model.split("/", 1)[0])
            elif default_provider:
                configured_providers.add(default_provider)
        except Exception:
            pass

    models_p = agent_dir / "models.json"
    if models_p.is_file():
        try:
            d = json.loads(models_p.read_text(encoding="utf-8"))
            for prov, pcfg in (d.get("providers") or {}).items():
                configured_providers.add(str(prov))
                for entry in (pcfg.get("models") or []):
                    mid = entry.get("id")
                    if mid:
                        full = f"{prov}/{mid}"
                        name = entry.get("name")
                        add(full, name or full, name or mid)
        except Exception:
            pass

    # Include every built-in model of the providers Pi is actually signed in to
    # (OAuth or stored key), so a login like GitHub Copilot is visible in the picker
    # even when settings.json has no enabledModels list.
    auth_types = _pi_auth_types(agent_dir)
    auth_providers = set(auth_types) | configured_providers
    live_copilot = _live_copilot_models(agent_dir) if "github-copilot" in auth_providers else None
    unavailable = _load_unavailable_models()

    if binary and auth_providers:
        try:
            r = subprocess.run([binary, "--list-models"], capture_output=True, text=True, timeout=15)
            listing = r.stdout if r.stdout.strip() else r.stderr
            if r.returncode == 0 and listing.strip():
                for prov, mid, thinking in _parse_pi_list_models(listing):
                    if prov not in auth_providers:
                        continue
                    if prov == "github-copilot" and live_copilot is not None and mid not in live_copilot:
                        continue
                    full_id = f"{prov}/{mid}"
                    if thinking:
                        thinking_ids.add(full_id)
                    add(full_id, full_id, mid)
        except Exception:
            pass

    if live_copilot is not None:
        # Also drop any stale github-copilot entry from settings.json that Copilot no longer enables,
        # and ensure every live-enabled Copilot chat model is represented.
        models = [
            m for m in models
            if not m["id"].startswith("github-copilot/") or m["id"].split("/", 1)[1] in live_copilot
        ]
        seen = {m["id"] for m in models}
        for mid in sorted(live_copilot):
            add(f"github-copilot/{mid}", f"github-copilot/{mid}", mid)

    if unavailable:
        models = [m for m in models if m["id"] not in unavailable]

    if not models:
        models = [dict(m) for m in FALLBACK_MODELS]

    with_efforts: list[dict] = []
    for m in models:
        with_efforts.append(m)
        if m["id"] not in thinking_ids:
            continue
        base_id = m["id"]
        base_short = m.get("short_label") or short_from_id(base_id)
        base_label = m.get("label") or base_id
        for level in MODEL_EFFORT_LEVELS:
            variant_id = f"{base_id}-{level}"
            if variant_id in unavailable:
                continue
            el = EFFORT_LABELS.get(level, level.title())
            with_efforts.append({
                "id": variant_id,
                "label": f"{base_label} ({el})",
                "short_label": f"{base_short} ({el})",
                "effort": level,
            })
    models = with_efforts
    _PI_MODELS_CACHE.update({"key": cache_key, "ts": now, "models": list(models)})
    return models

class PiAdapter(BaseAdapter):
    id = "pi"
    display_name = "Pi Agent (pi)"
    description = "Pi coding harness — multi-provider (Google Gemini, Colab DeepSeek, custom models) via JSON-RPC."

    def detect(self, override_path: str | None = None) -> dict:
        binary = _find_binary(override_path)
        models = _discover_pi_models(binary)
        if not binary:
            return {"available": False, "binary": None, "version": "", "models": models}
        return {"available": True, "binary": binary, "version": "installed", "models": models}

    def get_quota(self, override_path: str | None = None) -> dict:
        binary = _find_binary(override_path)
        if not binary:
            return {"adapter": self.id, "source": "unavailable", "auth_ready": False, "buckets": [], "model_quota": {}}
        models = _discover_pi_models(binary)
        auth_types = _pi_auth_types(_pi_agent_dir())
        providers = sorted({m["id"].split("/", 1)[0] for m in models if "/" in m.get("id", "")}) or ["google"]
        buckets: list[dict] = []
        model_quota: dict[str, dict] = {}
        any_ready = False
        plan_parts: list[str] = []
        agent_dir = _pi_agent_dir()
        for prov in providers:
            if "deepseek" in prov.lower() or "colab" in prov.lower():
                buckets.append({
                    "id": f"pi-{prov}",
                    "group": f"Pi · {prov}",
                    "label": f"{prov} · on-demand VM",
                    "window": "on-demand",
                    "remaining": None,
                    "reset_time": None,
                    "reset_eta": "",
                    "status": "unknown",
                    "description": "Colab-hosted open-weight model (manual/preset selection).",
                })
                continue
            if prov == "github-copilot":
                cop_q = _build_copilot_quota(agent_dir, models)
                if cop_q is not None:
                    cbuckets, cmq, cplan = cop_q
                    buckets.extend(cbuckets)
                    model_quota.update(cmq)
                    plan_parts.append(cplan)
                    any_ready = True
                    continue
            ready = prov in auth_types or prov == "google"
            auth_type = auth_types.get(prov, "configured")
            try:
                r = subprocess.run(
                    [binary, "auth", "check", "--provider", prov, "--json", "--no-refresh"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                raw = r.stdout.strip()
                idx = raw.find("{")
                if idx >= 0:
                    info = json.loads(raw[idx:])
                    ready = info.get("status") == "ready"
                    auth_type = str(info.get("authType") or info.get("status") or "configured")
            except Exception:
                pass
            if ready:
                any_ready = True
            is_api_key = "api_key" in auth_type.lower() or "apikey" in auth_type.lower() or auth_type.lower() == "env"
            st = ("metered" if is_api_key else "unknown") if ready else "unauthenticated"
            lbl = (
                f"{prov} · API key (pay-per-token)"
                if (ready and is_api_key)
                else (f"{prov} ({auth_type})" if ready else f"{prov} · not authenticated")
            )
            desc = (
                "Metered API billing — no 5h/weekly cap; 429 rate limits tracked at runtime."
                if st == "metered"
                else ("Usage window not reported by Pi; rate limits tracked at runtime." if ready else f"Run `pi auth login --provider {prov}`.")
            )
            buckets.append({
                "id": f"pi-{prov}",
                "group": f"Pi · {prov}",
                "label": lbl,
                "window": "metered" if st == "metered" else "runtime",
                "remaining": None,
                "reset_time": None,
                "reset_eta": "",
                "reset_when": "",
                "status": st,
                "description": desc,
            })
            for m in models:
                if m["id"].startswith(f"{prov}/"):
                    model_quota[m["id"]] = {
                        "group": f"Pi · {prov}",
                        "remaining": None,
                        "status": st,
                        "note": "pay-per-token API" if st == "metered" else ("not authenticated" if not ready else "usage not reported"),
                    }
        return {
            "adapter": self.id,
            "source": "live_quota" if plan_parts else "auth_probe",
            "auth_ready": any_ready or bool(providers),
            "plan": " · ".join(plan_parts) if plan_parts else "Pi Multi-Provider",
            "buckets": buckets,
            "model_quota": model_quota,
        }

    async def stream(self, req: RunRequest, cancel_event: asyncio.Event) -> AsyncIterator[StreamEvent]:
        binary = _find_binary(req.binary_override)
        if not binary:
            yield StreamEvent(type="error", text="Pi (`pi`) is not installed or not found.")
            return

        sess_dir = ensure_private_dir(
            Path(os.environ.get("KB_HARNESS_CONFIG_DIR", Path.home() / ".config" / "kb-harness")) / "pi_sessions"
        )
        pi_sid = safe_cli_token(req.backend_session_id or f"kb-{req.session_id}", "session_id")
        # Pi 0.73+ takes --session <path|id>; an id must already exist, while a path
        # opens it or creates a new session there. Keep one stable file per chat.
        if "/" in pi_sid or "\\" in pi_sid or pi_sid.endswith(".jsonl"):
            session_arg = pi_sid
        else:
            fname = re.sub(r"[^A-Za-z0-9._-]", "_", pi_sid).strip("._") or f"kb-{req.session_id}"
            session_arg = str(sess_dir / f"{fname}.jsonl")

        cmd = [binary, "--mode", "rpc", "--session-dir", str(sess_dir), "--session", session_arg]
        base_model, effort = split_model_effort(req.model or "")
        if base_model:
            model_tok = safe_cli_token(base_model, "model")
            if "/" in model_tok:
                prov, mid = model_tok.split("/", 1)
                cmd.extend(["--provider", safe_cli_token(prov, "provider"), "--model", safe_cli_token(mid, "model")])
            else:
                cmd.extend(["--model", model_tok])
        if effort:
            cmd.extend(["--thinking", safe_cli_token(effort, "thinking")])

        if req.mode == "plan":
            cmd.extend(["--tools", "read,grep,find,ls"])
        elif req.mode == "edit":
            cmd.extend(["--tools", "read,grep,find,ls,edit,write,bash"])

        extra_env: dict[str, str] = {}
        if (req.kb_root or (req.parallel_dir and req.mode != "plan")) and os.path.isfile(PI_KB_EXTENSION):
            cmd.extend(["--extension", PI_KB_EXTENSION])
            extra_env.update({
                "KB_GUARD_PYTHON": sys.executable,
                "KB_TOOL_GUARD_SCRIPT": TOOL_GUARD_SCRIPT,
                "KB_CLI_SCRIPT": KB_CLI_SCRIPT,
                "KB_CLAIMS_PYTHON": sys.executable,
                "KB_CLAIMS_SCRIPT": CLAIMS_SCRIPT,
            })

        prompt = build_effective_prompt(req)
        yield StreamEvent(type="session_id", text=session_arg)

        emitted_error = False
        with PushGuardEnv(allow_push=req.allow_push, extra_env=extra_env, req=req) as env:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=req.workspace_path,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                limit=STREAM_LIMIT,
                env=env,
            )
            track_process(req.session_id, proc.pid)  # for the Command view

            async def _abort_pi():
                if proc.stdin and not proc.stdin.is_closing():
                    proc.stdin.write(b'{"id":"abort-1","type":"abort"}\n')
                    await proc.stdin.drain()

            stderr_task = asyncio.create_task(drain_stderr(proc.stderr))
            watcher = asyncio.create_task(watch_cancel_with_kill(proc, cancel_event, on_abort=_abort_pi))
            try:
                assert proc.stdin is not None and proc.stdout is not None
                cmd_obj = {"id": "prompt-1", "type": "prompt", "message": prompt}
                proc.stdin.write((json.dumps(cmd_obj) + "\n").encode("utf-8"))
                await proc.stdin.drain()

                open_steps: dict[str, dict] = {}
                step_seq = 0
                usage_totals = {
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "cached_tokens": 0,
                    "total_tokens": 0,
                    "requests": 0,
                }
                while True:
                    line_b = await proc.stdout.readline()
                    if not line_b:
                        break
                    line = line_b.decode("utf-8", errors="replace").strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    rtype = rec.get("type")
                    if rtype == "response":
                        if not rec.get("success"):
                            emitted_error = True
                            yield StreamEvent(type="error", text=str(rec.get("error") or "Pi rejected command"))
                            break
                        if rec.get("command") == "prompt" and (rec.get("data") or {}).get("disposition") == "handled":
                            break
                    elif rtype == "message_update":
                        ev = rec.get("assistantMessageEvent") or {}
                        et = ev.get("type")
                        if et == "text_delta" and ev.get("delta"):
                            yield StreamEvent(type="delta", text=str(ev["delta"]))
                        elif et == "thinking_delta" and ev.get("delta"):
                            yield StreamEvent(type="thinking", text=str(ev["delta"]))
                    elif rtype == "message_end":
                        msg = rec.get("message") or {}
                        u = msg.get("usage")
                        if msg.get("role") == "assistant" and isinstance(u, dict) and u:
                            inp = int(u.get("input") or u.get("inputTokens") or u.get("input_tokens") or 0)
                            outp = int(u.get("output") or u.get("outputTokens") or u.get("output_tokens") or 0)
                            cached = int(u.get("cacheRead") or u.get("cache_read_input_tokens") or 0)
                            tot = int(u.get("totalTokens") or u.get("total_tokens") or 0) or (inp + outp + cached)
                            usage_totals["input_tokens"] += inp
                            usage_totals["output_tokens"] += outp
                            usage_totals["cached_tokens"] += cached
                            usage_totals["total_tokens"] += tot
                            usage_totals["requests"] += 1
                            yield StreamEvent(type="usage", data=dict(usage_totals))
                        if msg.get("stopReason") == "error":
                            emitted_error = True
                            err_msg = str(msg.get("errorMessage") or "Pi provider error")
                            low_err = err_msg.lower()
                            if req.model and any(k in low_err for k in ("model_deprecated", "model_not_available_for_integrator", "model_not_supported", "no longer available")):
                                _mark_model_unavailable(req.model)
                            if req.model and req.model.startswith("github-copilot/") and any(k in low_err for k in ("quota", "payment", "subscription", "plan", "402", "403")):
                                _invalidate_copilot_caches()
                            yield StreamEvent(type="error", text=err_msg)
                    elif rtype == "tool_execution_start":
                        step_seq += 1
                        tid = str(rec.get("toolCallId") or f"pi-t-{step_seq}")
                        tname = str(rec.get("toolName") or "tool")
                        args = rec.get("args") if isinstance(rec.get("args"), dict) else {}
                        ev = tool_step(tid, tname, args, state="active")
                        if rec.get("parentToolCallId"):
                            ev.data["parent"] = str(rec["parentToolCallId"])
                        open_steps[tid] = dict(ev.data)
                        yield ev
                    elif rtype == "tool_execution_update":
                        tid = str(rec.get("toolCallId") or "")
                        base_data = open_steps.get(tid)
                        if base_data is not None:
                            out_txt = _extract_pi_result_text(rec.get("partialResult"))
                            if out_txt:
                                data = dict(base_data)
                                data["output"] = _clip(out_txt, MAX_STEP_OUTPUT)
                                open_steps[tid] = data
                                yield StreamEvent(type="tool", text=data["label"], data=data)
                    elif rtype == "tool_execution_end":
                        tid = str(rec.get("toolCallId") or "")
                        base_data = open_steps.pop(tid, None)
                        if base_data is None:
                            step_seq += 1
                            tid = tid or f"pi-t-{step_seq}"
                            args = rec.get("args") if isinstance(rec.get("args"), dict) else {}
                            base_data = tool_step(tid, str(rec.get("toolName") or "tool"), args, state="done").data
                        data = dict(base_data)
                        data["state"] = "error" if rec.get("isError") else "done"
                        out_txt = _extract_pi_result_text(rec.get("result"))
                        if out_txt:
                            data["output"] = _clip(out_txt, MAX_STEP_OUTPUT)
                        dur_ms = rec.get("durationMs")
                        if isinstance(dur_ms, (int, float)):
                            data["duration"] = round(float(dur_ms) / 1000.0, 2)
                        yield StreamEvent(type="tool", text=data["label"], data=data)
                    elif rtype in ("agent_end", "agent_settled", "session_error"):
                        # Pi 0.73 emits agent_end; keep agent_settled for older/newer builds.
                        if rtype == "session_error":
                            emitted_error = True
                            yield StreamEvent(type="error", text=str(rec.get("error") or "Pi session error"))
                        break

                try:
                    proc.stdin.close()
                except Exception:
                    pass
                rc = await proc.wait()
                stderr_txt = await stderr_task
                if cancel_event.is_set():
                    yield StreamEvent(type="status", text="Turn cancelled.")
                elif rc != 0 and not emitted_error:
                    yield StreamEvent(type="error", text=stderr_txt or f"pi exited with status {rc}")
                yield StreamEvent(type="done", data={"exit_code": rc})
            finally:
                watcher.cancel()
                if not stderr_task.done():
                    stderr_task.cancel()
                if proc.returncode is None:
                    proc.kill()
                    await proc.wait()


ADAPTER_CLASS = PiAdapter
