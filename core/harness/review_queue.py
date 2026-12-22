"""Staged review queue and zero-token turn efficiency detector for KB Harness.

Stores Efficiency Engine, skill-patch, and memory/rule proposals out-of-repo at
`~/.config/kb-harness/review_queue.json` (mode 600). Nothing auto-edits the
knowledgebase until the maintainer explicitly approves an item.

`detect_turn_efficiencies()` runs deterministically in Python (0 tokens) over a
finished turn's step list and returns lightweight suggestions only when a turn
shows clear repeatable or wasted effort.
"""
from __future__ import annotations

import collections
import datetime as dt
import json
import os
import secrets
from pathlib import Path
from typing import Any

from .config import DEFAULT_CONFIG_DIR, write_private_json

VALID_KINDS = ("efficiency", "skill_patch", "memory", "rule")
VALID_STATUSES = ("pending", "approved", "rejected")


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def default_queue_path() -> Path:
    env = os.environ.get("KB_REVIEW_QUEUE_PATH", "").strip()
    if env:
        return Path(env).expanduser()
    return DEFAULT_CONFIG_DIR / "review_queue.json"


class ReviewQueue:
    """Private JSON-backed staged proposal queue (mode 600)."""

    def __init__(self, path: Path | str | None = None):
        self.path = Path(path) if path else default_queue_path()

    def _load(self) -> dict[str, Any]:
        if not self.path.is_file():
            return {"version": 1, "items": []}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("items"), list):
                return data
        except (OSError, ValueError):
            pass
        return {"version": 1, "items": []}

    def _save(self, data: dict[str, Any]) -> None:
        write_private_json(self.path, data)

    def propose(
        self,
        *,
        kind: str,
        title: str,
        summary: str,
        evidence: str = "",
        target_path: str = "",
        patch_text: str = "",
        session_id: str = "",
    ) -> dict[str, Any]:
        k = (kind or "efficiency").strip().lower()
        if k not in VALID_KINDS:
            raise ValueError(f"Invalid proposal kind '{kind}'; expected one of {', '.join(VALID_KINDS)}")
        t = (title or "").strip()
        if not t:
            raise ValueError("Proposal title is required.")
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
        item = {
            "id": f"rq-{stamp}-{secrets.token_hex(3)}",
            "kind": k,
            "status": "pending",
            "title": t[:160],
            "summary": (summary or "").strip()[:2000],
            "evidence": (evidence or "").strip()[:1200],
            "target_path": (target_path or "").strip()[:300],
            "patch_text": (patch_text or "").strip()[:8000],
            "session_id": (session_id or "").strip()[:80],
            "created_at": _now_iso(),
            "decided_at": "",
            "decision_note": "",
        }
        data = self._load()
        data["items"].insert(0, item)
        # Keep the queue bounded without losing pending items.
        pending = [i for i in data["items"] if i.get("status") == "pending"]
        decided = [i for i in data["items"] if i.get("status") != "pending"][:100]
        data["items"] = pending + decided
        self._save(data)
        return item

    def list_items(self, status: str = "pending", limit: int = 50) -> list[dict[str, Any]]:
        data = self._load()
        want = (status or "pending").strip().lower()
        items = data.get("items") or []
        if want != "all":
            items = [i for i in items if i.get("status") == want]
        return items[: max(1, min(limit, 200))]

    def get_item(self, item_id: str) -> dict[str, Any] | None:
        for it in self._load().get("items") or []:
            if it.get("id") == item_id:
                return it
        return None

    def decide(
        self,
        item_id: str,
        *,
        status: str,
        note: str = "",
        kb_root: Path | str | None = None,
        apply_ledger: bool = False,
    ) -> dict[str, Any]:
        if status not in ("approved", "rejected"):
            raise ValueError("Decision status must be 'approved' or 'rejected'.")
        data = self._load()
        target = None
        for it in data.get("items") or []:
            if it.get("id") == item_id:
                target = it
                break
        if target is None:
            raise KeyError(f"Review item not found: {item_id}")

        target["status"] = status
        target["decided_at"] = _now_iso()
        target["decision_note"] = (note or "").strip()[:400]

        applied = False
        if status == "approved" and apply_ledger and target.get("kind") == "efficiency" and kb_root:
            ledger = Path(kb_root).resolve() / "core" / "efficiency_ledger.md"
            if ledger.is_file():
                today = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
                entry = (
                    f"\n### {target['title']} ({today}, queued `{target['id']}`)\n"
                    f"- **Summary:** {target.get('summary') or target['title']}\n"
                    f"- **Evidence:** {target.get('evidence') or 'Captured via review queue.'}\n"
                    f"- **Status:** approved candidate\n"
                )
                with open(ledger, "a", encoding="utf-8") as fh:
                    fh.write(entry)
                applied = True
                target["applied_to"] = "core/efficiency_ledger.md"

        self._save(data)
        return {"item": target, "applied": applied}


def detect_turn_efficiencies(steps: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Zero-token deterministic scan of a finished turn's tool steps.

    Returns compact efficiency suggestions only when clear wasted/repeatable
    patterns occurred (never fires on trivial Q&A or short turns).
    """
    if not steps or len(steps) < 4:
        return []

    suggestions: list[dict[str, str]] = []
    read_count = 0
    error_count = 0
    cmd_counts: collections.Counter[str] = collections.Counter()

    for st in steps:
        if not isinstance(st, dict):
            continue
        name = str(st.get("name") or "").lower()
        label = str(st.get("label") or "")
        state = str(st.get("state") or "").lower()
        if state == "error":
            error_count += 1
        if name in ("read_file", "view_file", "read"):
            read_count += 1
        elif name in ("run_command", "bash", "shell"):
            key = label.strip()[:60]
            if key:
                cmd_counts[key] += 1

    if read_count >= 6:
        suggestions.append({
            "kind": "efficiency",
            "title": "Heavy raw file reading in one turn",
            "evidence": f"{read_count} file-read tool calls in a single turn; consider a targeted `kb-tool search/read --section` or a dedicated query script.",
        })

    repeated = [(k, n) for k, n in cmd_counts.most_common(3) if n >= 3]
    if repeated:
        top_cmd, top_n = repeated[0]
        suggestions.append({
            "kind": "efficiency",
            "title": "Repeated shell command pattern",
            "evidence": f"Ran `{top_cmd}` {top_n} times in one turn; candidate to codify as a script or `kb-tool` subcommand.",
        })

    if error_count >= 3:
        suggestions.append({
            "kind": "skill_patch",
            "title": "Repeated tool errors in one turn",
            "evidence": f"{error_count} tool steps errored in this turn; consider documenting the gotcha in the relevant skill or wrapping it in a script.",
        })

    return suggestions
