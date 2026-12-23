"""Unknown-model alarm: do the ranking, the routing chains and the price list still match the
models the agents offer? Costs no tokens.

A model nobody has scored counts as weak, so auto-pick quietly passes over a new release
(it happened with Claude 5.6). Shown by `kb-tool combos check` and in Settings > Routing Combos.
"""
from __future__ import annotations

from .combos import _match_candidates, format_entry
from .costs import load_pricing
from .quota import is_auto_eligible, parse_model


def audit_models(detected: list[dict], quotas: dict, combos: dict, enabled: list[str] | None = None) -> dict:
    """{"ok", "unranked", "missing", "unpriced"}; each list holds "adapter/model" strings or families."""
    priced = set(load_pricing().get("families") or {})
    unranked: list[str] = []
    unpriced: set[str] = set()
    options: list[dict] = []
    live: set[str] = set()
    for d in detected:
        aid = d.get("id")
        if not d.get("available") or (enabled and aid not in enabled) or not d.get("models"):
            continue
        live.add(aid)
        rows = (quotas.get(aid) or {}).get("model_quota") or {}
        for m in d["models"]:
            mid = str(m.get("id") or "")
            p = parse_model(aid, mid, str(m.get("label") or ""))
            options.append({"adapter": aid, "model": mid, "family": p["family"]})
            # Only models that could be picked automatically: a manual-only one needs no score.
            if not mid or not is_auto_eligible(mid) or (rows.get(mid) or {}).get("auto_eligible") is False:
                continue
            if not p["known"]:
                unranked.append(f"{aid}/{mid}")
            elif p["family"] not in priced and aid != "opencode":
                unpriced.add(p["family"])
    missing = [
        f"{name}: {format_entry(e)}" for name, entries in combos.items() for e in entries
        if e["adapter"] in live and not _match_candidates(e, options)
    ]
    return {"ok": not (unranked or missing), "unranked": unranked, "missing": missing, "unpriced": sorted(unpriced)}
