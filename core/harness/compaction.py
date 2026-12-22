"""Deterministic, zero-token compaction and continuity context builder (Phase 4).

Replaces the fixed 16 x 2,000 continuity paste with a character-budgeted window
(default ~24k chars): recent messages verbatim (capped ~3k each) plus a
Python-built extractive summary of older messages (headings, decisions, file
paths, Outcome lines). The same summariser powers `/compact` and soft
auto-compaction (past 40 messages or 60k chars). Originals stay in `messages`
with `compacted = 1` so rewind, fork, export, and FTS5 recall stay lossless.
"""
from __future__ import annotations

import re
from typing import Any

DEFAULT_CONTINUITY_BUDGET = 24000
DEFAULT_MSG_CHAR_CAP = 3000
DEFAULT_AUTO_COMPACT_MSGS = 40
DEFAULT_AUTO_COMPACT_CHARS = 60000
DEFAULT_KEEP_RECENT = 6

_HEADING_RE = re.compile(r"^\s{0,3}(#{1,4})\s+(.+?)\s*#*\s*$")
_DECISION_RE = re.compile(
    r"^\s*(?:[-*]\s+)?(?:\*\*)?(Outcome|Decision|Confirmed|Agreed|Next|Where we stopped|Plan|Status)(?:\*\*)?\s*[:—-]\s*(.+)$",
    re.I,
)
_PATH_RE = re.compile(
    r"(?:^|[\s`(\"'\[])([a-zA-Z0-9_.-]+(?:/[a-zA-Z0-9_.-]+)+\.(?:py|js|mjs|ts|tsx|md|json|html|css|sh|yaml|yml|toml|sql|txt))"
)
_NOISE_PREFIXES = (
    "[KB-HARNESS ",
    "[PRIOR CONVERSATION CONTEXT]",
    "[END CONTEXT",
)


def _clean_line(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def _first_meaningful_line(text: str, limit: int = 200) -> str:
    for raw in (text or "").splitlines():
        s = raw.strip()
        if not s or s.startswith("```") or s.startswith("---"):
            continue
        if any(s.startswith(p) for p in _NOISE_PREFIXES):
            continue
        return _clean_line(s)[:limit]
    return _clean_line(text)[:limit]


def summarize_messages(messages: list[dict[str, Any]], max_chars: int = 8000) -> str:
    """Build a deterministic extractive summary of `messages` with zero LLM calls."""
    if not messages:
        return ""

    headings: list[str] = []
    seen_h: set[str] = set()
    decisions: list[str] = []
    seen_d: set[str] = set()
    paths: list[str] = []
    seen_p: set[str] = set()
    turns: list[str] = []

    for m in messages:
        content = str(m.get("content") or "")
        role = "User" if m.get("role") == "user" else "Assistant"
        if not content.strip():
            continue

        # Extract headings, decisions, and file paths
        for ln in content.splitlines():
            mh = _HEADING_RE.match(ln)
            if mh:
                h = _clean_line(mh.group(2))[:100]
                if h and h.lower() not in seen_h and len(headings) < 20:
                    seen_h.add(h.lower())
                    headings.append(h)
            md = _DECISION_RE.match(ln)
            if md:
                d = f"{md.group(1)}: {_clean_line(md.group(2))[:180]}"
                if d.lower() not in seen_d and len(decisions) < 20:
                    seen_d.add(d.lower())
                    decisions.append(d)
            for mp in _PATH_RE.finditer(ln):
                p = mp.group(1).strip(".,;:)")
                if p not in seen_p and len(paths) < 30:
                    seen_p.add(p)
                    paths.append(p)

        snippet = _first_meaningful_line(content, limit=180)
        if snippet:
            turns.append(f"- **{role}:** {snippet}")

    parts: list[str] = [f"**[Compacted Session Summary — {len(messages)} older message(s)]**"]
    if headings:
        parts.append("\n**Topics / Headings:** " + " · ".join(headings[:14]))
    if decisions:
        parts.append("\n**Key Decisions & Outcomes:**\n" + "\n".join(f"- {d}" for d in decisions[:12]))
    if paths:
        parts.append("\n**Referenced Files:** " + ", ".join(f"`{p}`" for p in paths[:20]))

    header_block = "\n".join(parts)
    remaining = max(400, max_chars - len(header_block) - 40)

    if turns:
        turn_lines: list[str] = ["\n**Turn Digest:**"]
        used = 0
        # Prefer first 2 turns (initial ask) + most recent turns that fit
        selected: list[str] = []
        if len(turns) <= 12:
            selected = turns
        else:
            selected = turns[:2] + [f"- *({len(turns) - 10} middle turns condensed above)*"] + turns[-8:]
        for tl in selected:
            if used + len(tl) + 1 > remaining:
                break
            turn_lines.append(tl)
            used += len(tl) + 1
        header_block = header_block + "\n" + "\n".join(turn_lines)

    if len(header_block) > max_chars:
        header_block = header_block[: max_chars - 24].rstrip() + "\n... (summary capped)"
    return header_block


def build_continuity_context(
    messages: list[dict[str, Any]],
    *,
    char_budget: int = DEFAULT_CONTINUITY_BUDGET,
    msg_cap: int = DEFAULT_MSG_CHAR_CAP,
) -> str:
    """Pack prior conversation into `char_budget`: recent verbatim + extractive summary of older."""
    if not messages:
        return ""

    # Reserve up to ~70% of budget for recent verbatim messages (always try to include at least 2)
    recent_budget = max(2000, int(char_budget * 0.72))
    recent_rev: list[tuple[dict[str, Any], str]] = []
    used = 0

    for m in reversed(messages):
        who = "User" if m.get("role") == "user" else "Assistant"
        body = str(m.get("content") or "")
        if len(body) > msg_cap:
            body = body[: msg_cap - 18].rstrip() + "\n... [truncated]"
        entry = f"{who}: {body}"
        if recent_rev and (used + len(entry) + 2 > recent_budget):
            if len(recent_rev) >= 2:
                break
        recent_rev.append((m, entry))
        used += len(entry) + 2

    recent_rev.reverse()
    split_idx = len(messages) - len(recent_rev)
    older = messages[:split_idx]

    ctx_parts: list[str] = ["[PRIOR CONVERSATION CONTEXT]"]
    if older:
        summary_budget = max(1200, char_budget - used - 200)
        summary = summarize_messages(older, max_chars=summary_budget)
        if summary:
            ctx_parts.append(summary)
    for _, entry in recent_rev:
        ctx_parts.append(entry)
    ctx_parts.append("[END CONTEXT — CONTINUE FROM HERE]\n")
    return "\n\n".join(ctx_parts) + "\n"


def should_auto_compact(
    active_messages: list[dict[str, Any]],
    *,
    msg_threshold: int = DEFAULT_AUTO_COMPACT_MSGS,
    char_threshold: int = DEFAULT_AUTO_COMPACT_CHARS,
) -> bool:
    """Return True when active (non-summary) messages cross the soft auto-compact threshold."""
    real = [m for m in active_messages if not (m.get("meta") or {}).get("compacted_summary")]
    if len(real) >= msg_threshold:
        return True
    total_chars = sum(len(str(m.get("content") or "")) for m in real)
    return total_chars >= char_threshold


def soft_compact_session(
    store: Any,
    sid: str,
    *,
    keep_recent: int = DEFAULT_KEEP_RECENT,
    max_summary_chars: int = 8000,
) -> dict[str, Any]:
    """Soft-compact older active messages into a deterministic summary row.

    Originals stay in the `messages` table with `compacted = 1` so rewind,
    fork, export, and FTS5 recall remain lossless.
    """
    active = store.list_messages(sid, limit=1000, include_compacted=False)
    real = [m for m in active if not (m.get("meta") or {}).get("compacted_summary")]
    if len(real) <= keep_recent:
        return {"ok": True, "compacted": 0, "message": "Session is already compact.", "messages": active}

    cutoff_id = real[-keep_recent]["id"]
    to_fold = [m for m in active if m["id"] < cutoff_id]
    if not to_fold:
        return {"ok": True, "compacted": 0, "message": "Session is already compact.", "messages": active}

    real_folded = [m for m in to_fold if not (m.get("meta") or {}).get("compacted_summary")]
    summary_text = summarize_messages(to_fold, max_chars=max_summary_chars)
    fold_ids = [m["id"] for m in to_fold]
    store.mark_messages_compacted(sid, fold_ids)
    summary_msg = store.add_message(
        sid,
        "assistant",
        summary_text,
        meta={
            "compacted": True,
            "compacted_summary": True,
            "covers_count": len(real_folded),
            "covers_up_to_id": to_fold[-1]["id"],
        },
        index_fts=False,
    )
    # Clear backend_session_id so the next turn uses the compact continuity paste
    store.update_session(sid, backend_session_id="")
    return {
        "ok": True,
        "compacted": len(real_folded),
        "summary_message": summary_msg,
        "message": f"Soft-compacted {len(real_folded)} older messages into a deterministic summary (originals kept in DB).",
        "messages": store.list_messages(sid, limit=500, include_compacted=False),
    }
