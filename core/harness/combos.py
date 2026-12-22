"""Phase 5: Explicit named routing combos for KB Harness.

Combos let the maintainer define ordered `adapter/model` fallback chains per task
kind (`knowledge`, `code`, `cheap`, `general`, plus any custom names) in
`~/.config/kb-harness/config.json` under `"combos"`.

Both combo walking and `quota.pick_fallback()` use `quota.is_option_eligible()` so
exhausted, busy, unauthenticated, vetoed, cooled-down, or `usage_credits` models
(such as Claude Fable) are consistently skipped.
"""
from __future__ import annotations

import re
from typing import Any, Callable

from .quota import FALLBACK_MIN_TIERS, is_option_eligible, pick_fallback

BUILTIN_COMBO_NAMES = ("knowledge", "code", "cheap", "general")

DEFAULT_COMBOS: dict[str, list[dict[str, Any]]] = {
    # Accuracy-first (wiki, skills, citations): flagship/strong models only, cross-bucket failover.
    "knowledge": [
        {"adapter": "claude", "model": "sonnet"},
        {"adapter": "agy", "model": "gemini-4-neon-medium"},
        {"adapter": "agy", "model": "claude-sonnet-5-5-medium"},
        {"adapter": "claude", "model": "opus"},
        {"adapter": "agy", "model": "claude-opus-5-5-medium"},
        {"adapter": "agy", "model": "gemini-4-neon-high"},
        {"adapter": "agy", "model": "gemini-4-carbon-medium"},
        {"adapter": "gemini", "model": "gemini-2.5-pro"},
    ],
    # Implementation, debugging, refactors: strong daily drivers -> cross-pool Claude -> zero-retention free failover.
    "code": [
        {"adapter": "agy", "model": "gemini-4-neon-medium"},
        {"adapter": "claude", "model": "sonnet"},
        {"adapter": "agy", "model": "claude-sonnet-5-5-medium"},
        {"adapter": "agy", "model": "claude-opus-5-5-medium"},
        {"adapter": "claude", "model": "opus"},
        {"adapter": "agy", "model": "gemini-4-carbon-medium"},
        {"adapter": "opencode", "model": "opencode/deepseek-v4.1-flash-free"},
        {"adapter": "opencode", "model": "opencode/hy4-flash-free"},
        {"adapter": "gemini", "model": "gemini-2.5-pro"},
        {"adapter": "pi", "model": "google/gemini-4-hydrogen"},
    ],
    # Subagents, mechanical edits, bounded lookups: snappy low-cost tiers first, then $0 OpenCode Zen failover.
    "cheap": [
        {"adapter": "claude", "model": "haiku"},
        {"adapter": "agy", "model": "gemini-4-hydrogen-low"},
        {"adapter": "agy", "model": "gemini-4-carbon-low"},
        {"adapter": "gemini", "model": "gemini-3.5-flash"},
        {"adapter": "pi", "model": "google/gemini-flash-latest"},
        {"adapter": "opencode", "model": "opencode/deepseek-v4.1-flash-free"},
        {"adapter": "opencode", "model": "opencode/hy4-flash-free"},
    ],
    # Everyday mixed tasks: strong value first, smooth cross-provider failover.
    "general": [
        {"adapter": "claude", "model": "sonnet"},
        {"adapter": "agy", "model": "gemini-4-neon-medium"},
        {"adapter": "agy", "model": "claude-sonnet-5-5-medium"},
        {"adapter": "agy", "model": "gemini-4-carbon-medium"},
        {"adapter": "agy", "model": "claude-opus-5-5-medium"},
        {"adapter": "claude", "model": "opus"},
        {"adapter": "opencode", "model": "opencode/deepseek-v4.1-flash-free"},
        {"adapter": "opencode", "model": "opencode/hy4-flash-free"},
        {"adapter": "gemini", "model": "gemini-2.5-pro"},
    ],
}

_COMBO_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")


def validate_combo_name(name: str) -> str:
    clean = (name or "").strip().lower()
    if not _COMBO_NAME_RE.match(clean):
        raise ValueError(f"Invalid combo name {name!r}: use 1-32 lowercase letters, digits, '-' or '_'.")
    return clean


def normalize_entry(raw: Any) -> dict[str, Any]:
    """Parse 'adapter/model' string or dict into {'adapter', 'model', 'allow_usage_credits'}."""
    if isinstance(raw, str):
        s = raw.strip()
        if not s:
            raise ValueError("Empty combo entry.")
        if "/" in s:
            adapter, model = s.split("/", 1)
        else:
            adapter, model = s, "*"
        adapter = adapter.strip().lower()
        model = model.strip()
        if not adapter:
            raise ValueError(f"Missing adapter in combo entry {raw!r}.")
        return {"adapter": adapter, "model": model or "*", "allow_usage_credits": False}
    if isinstance(raw, dict):
        adapter = str(raw.get("adapter") or "").strip().lower()
        model = str(raw.get("model") or "*").strip() or "*"
        if not adapter:
            raise ValueError(f"Missing adapter in combo entry {raw!r}.")
        return {
            "adapter": adapter,
            "model": model,
            "allow_usage_credits": bool(raw.get("allow_usage_credits", False)),
        }
    raise ValueError(f"Unsupported combo entry type: {type(raw).__name__}")


def normalize_entries(entries: list[Any]) -> list[dict[str, Any]]:
    if not isinstance(entries, list) or not entries:
        raise ValueError("Combo must be a non-empty list of adapter/model entries.")
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for item in entries:
        norm = normalize_entry(item)
        key = (norm["adapter"], norm["model"].lower())
        if key in seen:
            continue
        seen.add(key)
        out.append(norm)
    return out


def format_entry(entry: dict[str, Any]) -> str:
    base = f"{entry['adapter']}/{entry.get('model') or '*'}"
    if entry.get("allow_usage_credits"):
        return f"{base} (credits-ok)"
    return base


def get_combos(cfg_data: dict | None) -> dict[str, list[dict[str, Any]]]:
    """Return effective combos map: built-in defaults overlaid with user config."""
    out: dict[str, list[dict[str, Any]]] = {
        k: [dict(e) for e in v] for k, v in DEFAULT_COMBOS.items()
    }
    raw = (cfg_data or {}).get("combos")
    if isinstance(raw, dict):
        for name, entries in raw.items():
            try:
                cname = validate_combo_name(name)
                if entries is None:
                    continue
                out[cname] = normalize_entries(entries)
            except ValueError:
                continue
    return out


def _match_candidates(entry: dict[str, Any], options: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Find matching options in `rank_options` output (already best-first) for a combo entry."""
    aid = entry["adapter"].lower()
    target = (entry.get("model") or "*").strip().lower()
    same_adapter = [o for o in options if str(o.get("adapter") or "").lower() == aid]
    if not same_adapter:
        return []
    if target in ("*", ""):
        return same_adapter

    exact = [o for o in same_adapter if str(o.get("model") or "").lower() == target]
    if exact:
        return exact

    # Match provider-stripped suffix (e.g. "big-pickle" matches "opencode/big-pickle")
    short_matches = [
        o for o in same_adapter
        if str(o.get("model") or "").lower().split("/", 1)[-1] == target
    ]
    if short_matches:
        return short_matches

    # Match model family or prefix (e.g. "sonnet" -> "claude-sonnet-5.5", "colab-deepseek" -> model containing it)
    family_or_sub = [
        o for o in same_adapter
        if target in str(o.get("family") or "").lower()
        or target in str(o.get("model") or "").lower()
    ]
    return family_or_sub


def resolve_combo(
    combo_name: str,
    combos: dict[str, list[dict[str, Any]]],
    options: list[dict[str, Any]],
    *,
    task_kind: str | None = None,
    exclude: set[tuple[str, str]] | None = None,
    cooled: Callable[[str, str], bool] | None = None,
    allow_rank_fallback: bool = True,
) -> dict[str, Any]:
    """Walk `combo_name` in order, picking the first eligible entry with full trace.

    If every combo entry is ineligible and `allow_rank_fallback` is True, falls back
    to `pick_fallback()` using the same strict eligibility gate.
    """
    cname = (combo_name or "general").strip().lower()
    if cname not in combos:
        cname = "general" if "general" in combos else (next(iter(combos), "general"))
    entries = combos.get(cname) or []
    ex = exclude or set()
    cooled_fn = cooled or (lambda _a, _m: False)
    eff_kind = (task_kind or (cname if cname in FALLBACK_MIN_TIERS else "general")).lower()
    trace: list[dict[str, Any]] = []

    for entry in entries:
        label = format_entry(entry)
        cands = _match_candidates(entry, options)
        if not cands:
            trace.append({
                "entry": label,
                "matched": "",
                "status": "skipped",
                "reason": "adapter or model not available",
            })
            continue
        allow_credits = bool(entry.get("allow_usage_credits", False))
        picked_cand = None
        last_reason = "ineligible"
        last_matched = f"{cands[0]['adapter']}/{cands[0]['model']}"
        for cand in cands:
            ok, reason = is_option_eligible(
                cand,
                allow_usage_credits=allow_credits,
                exclude=ex,
                cooled=cooled_fn,
                tiers=None,  # explicit combo order overrides default tier filter
            )
            last_matched = f"{cand['adapter']}/{cand['model']}"
            if ok:
                picked_cand = cand
                break
            last_reason = reason
        if picked_cand is not None:
            trace.append({
                "entry": label,
                "matched": f"{picked_cand['adapter']}/{picked_cand['model']}",
                "status": "picked",
                "reason": "eligible",
            })
            return {
                "picked": picked_cand,
                "source": "combo",
                "combo": cname,
                "trace": trace,
            }
        trace.append({
            "entry": label,
            "matched": last_matched,
            "status": "skipped",
            "reason": last_reason,
        })

    if allow_rank_fallback:
        fb = pick_fallback(options, eff_kind, ex, cooled_fn)
        if fb:
            return {
                "picked": fb,
                "source": "rank_fallback",
                "combo": cname,
                "trace": trace,
            }

    return {
        "picked": None,
        "source": "none",
        "combo": cname,
        "trace": trace,
    }
