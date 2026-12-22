"""Phase 5: Cost-at-list-price accounting for KB Harness.

Computes list-price equivalent USD (what usage would cost at published API list
prices) alongside actual metered spend ($0 for subscriptions/free/local) from
`model_usage.json` and `harness.db`. Pure Python, zero tokens.
"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
from pathlib import Path
from typing import Any

from .config import DEFAULT_CONFIG_DIR
from .quota import USAGE_FILE_NAME, parse_model

PRICING_PATH = Path(__file__).resolve().parent / "pricing.json"


def load_pricing(config_dir: Path = DEFAULT_CONFIG_DIR) -> dict[str, Any]:
    """Load bundled pricing.json overlaid with optional ~/.config/kb-harness/pricing_override.json."""
    try:
        base = json.loads(PRICING_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        base = {"version": 1, "updated": "", "currency": "USD", "families": {}, "tier_defaults": {}, "free_model_substrings": []}
    override_path = Path(config_dir) / "pricing_override.json"
    if override_path.is_file():
        try:
            ov = json.loads(override_path.read_text(encoding="utf-8"))
            if isinstance(ov, dict):
                if isinstance(ov.get("families"), dict):
                    base.setdefault("families", {}).update(ov["families"])
                if isinstance(ov.get("tier_defaults"), dict):
                    base.setdefault("tier_defaults", {}).update(ov["tier_defaults"])
        except (OSError, json.JSONDecodeError):
            pass
    return base


def lookup_price(adapter_id: str, model_id: str, pricing: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return per-1M token list-price rates and billing classification for (adapter, model)."""
    table = pricing if pricing is not None else load_pricing()
    aid = (adapter_id or "").strip().lower()
    mid = (model_id or "").strip()
    low = mid.lower()
    free_subs = [s.lower() for s in (table.get("free_model_substrings") or [])]

    if aid == "opencode" or any(tok in low for tok in free_subs):
        return {
            "input": 0.0,
            "output": 0.0,
            "cached_read": 0.0,
            "pricing_key": "free/local",
            "billing_class": "free",
            "estimated_rate": False,
        }

    p = parse_model(aid, mid)
    fam = p["family"]
    families = table.get("families") or {}
    if fam in families:
        row = families[fam]
        return {
            "input": float(row.get("input", 0.0)),
            "output": float(row.get("output", 0.0)),
            "cached_read": float(row.get("cached_read", 0.0)),
            "pricing_key": fam,
            "billing_class": "subscription",
            "estimated_rate": bool(row.get("tier_ref", False)),
        }

    tiers = table.get("tier_defaults") or {}
    tkey = f"{p['vendor']}:{p['tier']}"
    row = tiers.get(tkey) or tiers.get(f"other:{p['tier']}") or {"input": 0.5, "output": 2.0, "cached_read": 0.05}
    return {
        "input": float(row.get("input", 0.0)),
        "output": float(row.get("output", 0.0)),
        "cached_read": float(row.get("cached_read", 0.0)),
        "pricing_key": tkey,
        "billing_class": "subscription",
        "estimated_rate": True,
    }


def estimate_cost(
    adapter_id: str,
    model_id: str,
    *,
    input_tokens: int = 0,
    output_tokens: int = 0,
    cached_tokens: int = 0,
    total_tokens: int = 0,
    content_chars: int = 0,
    metered: bool = False,
    pricing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute list-price equivalent USD (and metered USD if pay-per-token)."""
    rate = lookup_price(adapter_id, model_id, pricing)
    inp = max(0, int(input_tokens or 0))
    outp = max(0, int(output_tokens or 0))
    cached = max(0, int(cached_tokens or 0))
    tot = max(0, int(total_tokens or 0))
    estimated = bool(rate["estimated_rate"])

    if inp == 0 and outp == 0:
        if tot > 0:
            inp = int(tot * 0.75)
            outp = max(0, tot - inp)
            estimated = True
        elif content_chars > 0:
            approx_toks = max(1, int(content_chars // 4))
            inp = int(approx_toks * 0.75)
            outp = max(0, approx_toks - inp)
            tot = approx_toks
            estimated = True
    else:
        if tot == 0:
            tot = inp + outp + cached

    list_usd = (
        (inp * rate["input"])
        + (outp * rate["output"])
        + (cached * rate["cached_read"])
    ) / 1_000_000.0
    metered_usd = list_usd if (metered and rate["billing_class"] != "free") else 0.0

    return {
        "input_tokens": inp,
        "output_tokens": outp,
        "cached_tokens": cached,
        "total_tokens": tot,
        "list_usd": round(list_usd, 6),
        "metered_usd": round(metered_usd, 6),
        "estimated": estimated,
        "pricing_key": rate["pricing_key"],
        "billing_class": "metered" if metered else rate["billing_class"],
    }


def _parse_usage_key(key: str) -> tuple[str, str]:
    if ":" in key:
        a, m = key.split(":", 1)
        return a, ("" if m == "*" else m)
    return key, ""


def _load_usage_file(config_dir: Path) -> dict[str, dict[str, dict]]:
    path = Path(config_dir) / USAGE_FILE_NAME
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _session_rollups(db_path: Path, days: int, pricing: dict[str, Any], limit: int = 15) -> list[dict[str, Any]]:
    if not db_path.is_file():
        return []
    cutoff_iso = ""
    if days > 0:
        cutoff_iso = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S")
    rows_out: list[dict[str, Any]] = []
    try:
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        try:
            q = (
                "SELECT s.id, s.title, s.adapter, s.model, s.imported, s.archived, "
                "m.content, m.meta_json, m.created_at "
                "FROM messages m JOIN sessions s ON s.id = m.session_id "
                "WHERE m.role = 'assistant' "
            )
            params: list[Any] = []
            if cutoff_iso:
                q += "AND m.created_at >= ? "
                params.append(cutoff_iso)
            cur = conn.execute(q, params)
            agg: dict[str, dict[str, Any]] = {}
            for r in cur:
                sid = r["id"]
                meta = {}
                try:
                    meta = json.loads(r["meta_json"] or "{}")
                except json.JSONDecodeError:
                    meta = {}
                usage = meta.get("usage") if isinstance(meta.get("usage"), dict) else {}
                aid = str(meta.get("adapter") or r["adapter"] or "")
                mid = str(meta.get("model") or r["model"] or "")
                inp = int(float(usage.get("input_tokens") or usage.get("input") or usage.get("prompt_tokens") or 0))
                outp = int(float(usage.get("output_tokens") or usage.get("output") or usage.get("completion_tokens") or 0))
                cached = int(float(usage.get("cache_read_input_tokens") or usage.get("cached_tokens") or 0))
                tot = int(float(usage.get("total_tokens") or usage.get("total") or 0))
                est = estimate_cost(
                    aid,
                    mid,
                    input_tokens=inp,
                    output_tokens=outp,
                    cached_tokens=cached,
                    total_tokens=tot,
                    content_chars=len(r["content"] or "") * 4,  # include rough prompt context if no usage
                    pricing=pricing,
                )
                bucket = agg.setdefault(sid, {
                    "session_id": sid,
                    "title": r["title"] or "(untitled)",
                    "adapter": aid,
                    "model": mid,
                    "turns": 0,
                    "tokens": 0,
                    "list_usd": 0.0,
                    "metered_usd": 0.0,
                    "estimated": False,
                })
                bucket["turns"] += 1
                bucket["tokens"] += est["total_tokens"]
                bucket["list_usd"] += est["list_usd"]
                bucket["metered_usd"] += est["metered_usd"]
                if est["estimated"]:
                    bucket["estimated"] = True
            for b in agg.values():
                b["list_usd"] = round(b["list_usd"], 4)
                b["metered_usd"] = round(b["metered_usd"], 4)
                rows_out.append(b)
            rows_out.sort(key=lambda x: (-x["list_usd"], -x["tokens"]))
            return rows_out[:limit]
        finally:
            conn.close()
    except sqlite3.Error:
        return []


def _db_char_fallback(db_path: Path) -> dict[tuple[str, str, str], int]:
    """Sum stored message chars per (YYYY-MM-DD, adapter, model) to backfill 0-token usage rows."""
    if not db_path.is_file():
        return {}
    out: dict[tuple[str, str, str], int] = {}
    try:
        conn = sqlite3.connect(str(db_path))
        try:
            cur = conn.execute(
                "SELECT SUBSTR(m.created_at, 1, 10) AS day, s.adapter, s.model, SUM(LENGTH(m.content)) "
                "FROM messages m JOIN sessions s ON s.id = m.session_id "
                "WHERE s.imported = 0 GROUP BY day, s.adapter, s.model"
            )
            for day, aid, mid, chars in cur:
                if day and aid and chars:
                    out[(str(day), str(aid), str(mid or ""))] = int(chars)
        finally:
            conn.close()
    except sqlite3.Error:
        return {}
    return out


def summarize_costs(
    config_dir: Path = DEFAULT_CONFIG_DIR,
    *,
    db_path: Path | None = None,
    days: int = 30,
) -> dict[str, Any]:
    """Build cost-at-list-price rollups for today, 7d, 30d, and all-time."""
    cfg_dir = Path(config_dir)
    pricing = load_pricing(cfg_dir)
    usage_data = _load_usage_file(cfg_dir)
    effective_db = db_path if db_path is not None else (cfg_dir / "harness.db")
    db_chars = _db_char_fallback(effective_db)
    today_dt = dt.date.today()
    today_s = today_dt.isoformat()
    cut_7 = (today_dt - dt.timedelta(days=6)).isoformat()
    cut_30 = (today_dt - dt.timedelta(days=29)).isoformat()
    cut_req = (today_dt - dt.timedelta(days=max(0, days - 1))).isoformat() if days > 0 else ""

    def _empty_win() -> dict[str, Any]:
        return {"turns": 0, "requests": 0, "input_tokens": 0, "output_tokens": 0, "tokens": 0, "list_usd": 0.0, "metered_usd": 0.0, "estimated": False}

    windows = {"today": _empty_win(), "7d": _empty_win(), "30d": _empty_win(), "all": _empty_win()}
    by_model: dict[str, dict[str, Any]] = {}
    by_adapter: dict[str, dict[str, Any]] = {}
    by_day: list[dict[str, Any]] = []

    for day_str in sorted(usage_data.keys()):
        day_rows = usage_data.get(day_str) or {}
        if not isinstance(day_rows, dict):
            continue
        day_list_usd = 0.0
        day_metered_usd = 0.0
        day_tokens = 0
        day_turns = 0
        in_req = (not cut_req) or (day_str >= cut_req)

        for raw_key, stats in day_rows.items():
            if not isinstance(stats, dict):
                continue
            aid, mid = _parse_usage_key(raw_key)
            turns = int(stats.get("turns") or 0)
            reqs = int(stats.get("requests") or 0)
            inp = int(stats.get("input") or 0)
            outp = int(stats.get("output") or 0)
            cached = int(stats.get("cached") or 0)
            tot = int(stats.get("tokens") or (inp + outp + cached))
            fallback_chars = 0
            if inp == 0 and outp == 0 and tot == 0 and turns > 0:
                # Historical row recorded before adapter usage telemetry was wired:
                # estimate from stored DB message chars for that (day, adapter, model),
                # else a conservative 2,000 chars (~500 tokens) per turn, flagged estimated=True.
                fallback_chars = db_chars.get((day_str, aid, mid)) or (turns * 2000)
            est = estimate_cost(
                aid,
                mid,
                input_tokens=inp,
                output_tokens=outp,
                cached_tokens=cached,
                total_tokens=tot,
                content_chars=fallback_chars,
                pricing=pricing,
            )
            if stats.get("estimated") or fallback_chars > 0:
                est["estimated"] = True

            def _add(target: dict[str, Any]) -> None:
                target["turns"] += turns
                target["requests"] += reqs
                target["input_tokens"] += est["input_tokens"]
                target["output_tokens"] += est["output_tokens"]
                target["tokens"] += est["total_tokens"]
                target["list_usd"] += est["list_usd"]
                target["metered_usd"] += est["metered_usd"]
                if est["estimated"]:
                    target["estimated"] = True

            _add(windows["all"])
            if day_str >= cut_30:
                _add(windows["30d"])
            if day_str >= cut_7:
                _add(windows["7d"])
            if day_str == today_s:
                _add(windows["today"])

            if in_req:
                day_list_usd += est["list_usd"]
                day_metered_usd += est["metered_usd"]
                day_tokens += est["total_tokens"]
                day_turns += turns

                mkey = f"{aid}/{mid or 'default'}"
                mb = by_model.setdefault(mkey, {
                    "key": mkey,
                    "adapter": aid,
                    "model": mid or "default",
                    "pricing_key": est["pricing_key"],
                    "billing_class": est["billing_class"],
                    "turns": 0,
                    "requests": 0,
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "tokens": 0,
                    "list_usd": 0.0,
                    "metered_usd": 0.0,
                    "estimated": False,
                })
                _add(mb)

                ab = by_adapter.setdefault(aid, {
                    "adapter": aid,
                    "turns": 0,
                    "requests": 0,
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "tokens": 0,
                    "list_usd": 0.0,
                    "metered_usd": 0.0,
                    "estimated": False,
                })
                _add(ab)

        if in_req and (day_turns or day_tokens):
            by_day.append({
                "day": day_str,
                "turns": day_turns,
                "tokens": day_tokens,
                "list_usd": round(day_list_usd, 4),
                "metered_usd": round(day_metered_usd, 4),
            })

    for w in windows.values():
        w["list_usd"] = round(w["list_usd"], 4)
        w["metered_usd"] = round(w["metered_usd"], 4)
        w["saved_usd"] = round(max(0.0, w["list_usd"] - w["metered_usd"]), 4)

    models_list = sorted(by_model.values(), key=lambda x: (-x["list_usd"], -x["tokens"], x["key"]))
    for m in models_list:
        m["list_usd"] = round(m["list_usd"], 4)
        m["metered_usd"] = round(m["metered_usd"], 4)

    adapters_list = sorted(by_adapter.values(), key=lambda x: (-x["list_usd"], -x["tokens"], x["adapter"]))
    for a in adapters_list:
        a["list_usd"] = round(a["list_usd"], 4)
        a["metered_usd"] = round(a["metered_usd"], 4)

    sessions_list = _session_rollups(effective_db, days, pricing)

    return {
        "currency": pricing.get("currency", "USD"),
        "pricing_updated": pricing.get("updated", ""),
        "days": days,
        "windows": windows,
        "by_model": models_list,
        "by_adapter": adapters_list,
        "by_session": sessions_list,
        "by_day": by_day,
    }
