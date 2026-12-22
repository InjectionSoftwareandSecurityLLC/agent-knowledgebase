"""Deterministic pre-router classifier for KB harness turns.

Runs in Python (<10 ms, 0 tokens, fail-open) BEFORE spawning a sub-harness.
When the user's message clearly asks for a KB lookup, task-board status, or
KB health/gate check, the harness executes the codified `kb-tool` Python
function directly and injects a compact `[KB-TOOL PRE-ROUTED]` block into the
turn context — so the sub-harness starts with exact structured results instead
of sifting through raw `.md` files.

Design hook: pass `classifier_fn` to plug in an optional cheap-model classifier
(e.g. Haiku / Flash-Lite) later when deterministic rules return None.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Callable

from . import kb_cli
from .kb_api import run_kb_health

_TASKS_RE = re.compile(
    r"\b(what(?:'s| is)\s+next|open\s+tasks?|waiting\s+tasks?|task\s*(?:list|board)|tasks\.md|what\s+tasks?\s+are)\b",
    re.I,
)
_HEALTH_RE = re.compile(
    r"\b(run\s+(?:the\s+)?(?:kb\s+)?(?:integrity|health)\s+check|check\s+(?:kb\s+)?(?:integrity|health))\b",
    re.I,
)
_WIKI_QUERY_PATTERNS = (
    re.compile(r"(?:search|look\s*up|find|query|check)\s+(?:in\s+)?(?:the\s+)?(?P<kind>wiki|skills?|kb|knowledgebase)\s+(?:for|about|on)\s+(?P<q>[^?.!\n]{2,90})", re.I),
    re.compile(r"what\s+does\s+(?:the\s+)?(?P<kind>wiki|skills?|kb|knowledgebase)\s+(?:say|have)\s+(?:about|on|for)\s+(?P<q>[^?.!\n]{2,90})", re.I),
    re.compile(r"what(?:'s| is)\s+in\s+(?:the\s+)?(?P<kind>wiki|skills?|kb|knowledgebase)\s+(?:about|on|for)\s+(?P<q>[^?.!\n]{2,90})", re.I),
    re.compile(r"find\s+(?:me\s+)?(?:the\s+)?(?P<kind>wiki|skill)s?\s+(?:article|page|entry)?\s*(?:for|about|on)\s+(?P<q>[^?.!\n]{2,90})", re.I),
)


def classify_intent(prompt: str) -> dict[str, Any] | None:
    """Return a structured route dict or None if no deterministic KB route applies."""
    text = (prompt or "").strip()
    if not text or len(text) > 1200:
        return None

    if _HEALTH_RE.search(text):
        return {"intent": "health"}

    if _TASKS_RE.search(text):
        low = text.lower()
        status = "waiting" if "waiting" in low else ("open" if "open" in low else "all")
        return {"intent": "tasks", "status": status}

    for pat in _WIKI_QUERY_PATTERNS:
        m = pat.search(text)
        if m:
            raw_kind = (m.group("kind") or "all").lower()
            kind = "wiki" if "wiki" in raw_kind else ("skills" if "skill" in raw_kind else "all")
            q = re.sub(r"[\"'`]+", "", m.group("q")).strip(" .,:;?!-")
            if len(q) >= 2:
                return {"intent": "search", "kind": kind, "query": q}
    return None


def _format_pre_routed(route: dict[str, Any], payload: dict[str, Any]) -> str:
    intent = route["intent"]
    if intent == "search":
        hits = payload.get("hits") or []
        lines = [
            f"[KB-TOOL PRE-ROUTED: search query={route['query']!r} type={route['kind']} ({len(hits)}/{payload.get('total', len(hits))} hits)]",
            "Use `kb-tool read <path> --section <Heading>` for targeted sections instead of dumping full files.",
        ]
        for h in hits[:8]:
            hd = f" | headings: {', '.join(h['headings'])}" if h.get("headings") else ""
            lines.append(f"- {h['path']} — {h['title']}{hd}")
            if h.get("snippet"):
                lines.append(f"  {h['snippet'][:220]}")
        if not hits:
            lines.append("- (no matches; refine with `kb-tool search <terms>`)")
        return "\n".join(lines)

    if intent == "tasks":
        lines = [
            f"[KB-TOOL PRE-ROUTED: tasks status={route['status']} ({payload.get('item_count', 0)} items)]",
        ]
        for sec in (payload.get("sections") or [])[:4]:
            lines.append(f"## {sec['section']}")
            for it in (sec.get("items") or [])[:8]:
                title = f"{it['title']}: " if it.get("title") else ""
                lines.append(f"- [{it['status']}] {title}{it.get('text', '')[:180]}")
        return "\n".join(lines)

    if intent == "health":
        counts = payload.get("counts") or {}
        lines = [
            f"[KB-TOOL PRE-ROUTED: integrity status={payload.get('status')} "
            f"errors={counts.get('errors', 0)} warnings={counts.get('warnings', 0)}]"
        ]
        for f in (payload.get("findings") or [])[:10]:
            lines.append(f"- [{f.get('severity')}] {f.get('path')}: {f.get('message')}")
        return "\n".join(lines)

    return ""


def pre_route_prompt(
    prompt: str,
    kb_root: Path | str,
    *,
    classifier_fn: Callable[[str], dict[str, Any] | None] | None = None,
) -> dict[str, Any] | None:
    """Classify `prompt`, run the matching codified KB tool, and return a pre-routed block.

    Fail-open: returns None if no intent matched or on any error.
    """
    try:
        route = classify_intent(prompt)
        if route is None and classifier_fn is not None:
            route = classifier_fn(prompt)
        if not route or not isinstance(route, dict):
            return None

        root = Path(kb_root).resolve()
        intent = route.get("intent")
        if intent == "search":
            payload = kb_cli.cmd_search(root, str(route.get("query") or ""), kind=str(route.get("kind") or "all"), limit=8)
        elif intent == "tasks":
            payload = kb_cli.cmd_tasks(root, status=str(route.get("status") or "all"))
        elif intent == "health":
            payload = run_kb_health(root, quick=True)
        else:
            return None

        block = _format_pre_routed(route, payload)
        if not block:
            return None
        return {"route": route, "payload": payload, "context_block": block}
    except Exception:
        return None
