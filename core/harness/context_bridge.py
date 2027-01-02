"""Cross-chat context bridge: read another chat's decisions and outcomes.

    .venv/bin/python -m core.harness.context_bridge SESSION_ID [--budget 4000]

Produces a deterministic extractive summary of another chat's messages using the
compaction summarizer (zero LLM calls). Shows headings, key decisions, file paths,
and a turn digest — enough for a handoff without reading raw transcripts.

Also usable as a library:

    from core.harness.context_bridge import bridge_context
    summary = bridge_context(config_dir, session_id, budget=4000)
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path

# Support both `python -m core.harness.context_bridge` and `python -I core/harness/context_bridge.py`.
_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))
try:
    from .compaction import summarize_messages
except ImportError:
    from compaction import summarize_messages

DEFAULT_BUDGET = 4000


def _load_messages(db_path: Path, session_id: str) -> list[dict]:
    """Load all non-compacted messages for a session from harness.db."""
    if not db_path.exists():
        return []
    conn = sqlite3.connect(str(db_path), timeout=5)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT role, content FROM messages WHERE session_id = ? AND (compacted IS NULL OR compacted = 0) "
            "ORDER BY rowid",
            (session_id,),
        ).fetchall()
        return [{"role": r["role"], "content": r["content"]} for r in rows]
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()


def _session_info(db_path: Path, session_id: str) -> dict | None:
    """Get session metadata."""
    if not db_path.exists():
        return None
    conn = sqlite3.connect(str(db_path), timeout=5)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(
            "SELECT title, adapter, model, status, created_at FROM sessions WHERE id = ?",
            (session_id,),
        ).fetchone()
        return dict(row) if row else None
    except sqlite3.OperationalError:
        return None
    finally:
        conn.close()


def _list_recent(db_path: Path, limit: int = 10) -> list[dict]:
    """List recent sessions for discovery."""
    if not db_path.exists():
        return []
    conn = sqlite3.connect(str(db_path), timeout=5)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT id, title, adapter, model, status, created_at FROM sessions "
            "WHERE title IS NOT NULL AND title != '' "
            "ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()


def bridge_context(config_dir: Path | str, session_id: str, *,
                   budget: int = DEFAULT_BUDGET) -> dict:
    """Read another chat's decisions/outcomes as a summary.

    Returns {ok, session_info, summary, message_count}.
    """
    config_dir = Path(config_dir)
    db_path = config_dir / "harness.db"

    info = _session_info(db_path, session_id)
    if not info:
        return {"ok": False, "error": f"Session {session_id} not found"}

    messages = _load_messages(db_path, session_id)
    if not messages:
        return {"ok": False, "error": f"No messages in session {session_id}"}

    summary = summarize_messages(messages, max_chars=budget)
    return {
        "ok": True,
        "session_info": info,
        "message_count": len(messages),
        "summary": summary,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("session_id", nargs="?", help="Session ID to summarize (omit to list recent)")
    ap.add_argument("--budget", type=int, default=DEFAULT_BUDGET,
                    help="Character budget for the summary (default: %(default)s)")
    ap.add_argument("--config-dir", default=None,
                    help="Harness config dir (default: ~/.config/kb-harness)")
    ap.add_argument("--list", action="store_true", dest="list_recent",
                    help="List recent sessions")
    ap.add_argument("--json", action="store_true", dest="json_out",
                    help="JSON output")
    args = ap.parse_args()

    config_dir = Path(args.config_dir or os.environ.get("KB_HARNESS_CONFIG_DIR") or Path.home() / ".config" / "kb-harness")

    if args.list_recent or not args.session_id:
        sessions = _list_recent(config_dir / "harness.db")
        if args.json_out:
            print(json.dumps(sessions, indent=2, default=str))
        else:
            for s in sessions:
                print(f"  {s['id']}  {s.get('status', '?'):12s}  {s.get('title', '(untitled)')[:50]}")
        return

    result = bridge_context(config_dir, args.session_id, budget=args.budget)
    if args.json_out:
        print(json.dumps(result, indent=2, default=str))
    elif result["ok"]:
        info = result["session_info"]
        print(f"Session: {args.session_id}")
        print(f"Title:   {info.get('title', '?')}")
        print(f"Model:   {info.get('adapter', '?')}/{info.get('model', '?')}")
        print(f"Status:  {info.get('status', '?')}")
        print(f"Messages: {result['message_count']}")
        print(f"\n{result['summary']}")
    else:
        print(f"Error: {result['error']}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
