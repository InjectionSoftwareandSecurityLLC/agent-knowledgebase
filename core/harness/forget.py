"""Find a conversation in harness.db and remove it for good (`kb-tool forget`).

Everywhere else "delete", "clear" and "forget our conversation" are soft: the chat leaves the screen
and the record stays. This is the one deliberate way to erase it.

A conversation is a whole chat, except the voice assistant's, which is one endless chat: there it is
a stretch of exchanges with no pause over GAP minutes, named `<chat>:<first>-<last>` (message ids).

Removing one also
- removes the chats of the subagents it started;
- notes what was removed (`forgotten` table), so the background import doesn't bring it back;
- takes voice exchanges out of the working copy that is handed to Gemini;
- rewrites the database file, because SQLite leaves deleted text readable in it.
It can't reach a command-line tool's own transcript or a backup; the result says so.
"""
from __future__ import annotations

import datetime as dt
import re
import sqlite3
from pathlib import Path

GAP = dt.timedelta(minutes=30)
REF_RE = re.compile(r"^([0-9a-f]{16})(?::(\d+)-(\d+))?$")


def _when(text: str) -> dt.datetime:
    t = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def _chains(store, sid: str) -> list[list[dict]]:
    """The conversations in a chat, as lists of messages."""
    sess = store.get_session(sid)
    msgs = store.list_messages(sid, limit=1_000_000, include_compacted=True)
    msgs.sort(key=lambda m: m["id"])
    if not sess or not msgs:
        return []
    if sess["source"] != "voice":
        return [msgs]
    out = [[msgs[0]]]
    for prev, m in zip(msgs, msgs[1:]):
        if _when(m["created_at"]) - _when(prev["created_at"]) > GAP:
            out.append([])
        out[-1].append(m)
    return out


def _describe(store, sid: str, chain: list[dict]) -> dict:
    sess = store.get_session(sid)
    voice = sess["source"] == "voice"
    first = next((m for m in chain if m["role"] == "user"), chain[0])
    return {
        "ref": f"{sid}:{chain[0]['id']}-{chain[-1]['id']}" if voice else sid,
        "title": sess["title"], "source": sess["source"], "messages": len(chain),
        "from": chain[0]["created_at"], "to": chain[-1]["created_at"],
        "starts": " ".join(first["content"].split())[:160],
    }


def find(store, query: str, *, source: str = "", limit: int = 10) -> list[dict]:
    """The conversations that mention `query`, best match first."""
    out: dict[str, dict] = {}
    cache: dict[str, list[list[dict]]] = {}
    for hit in store.search_messages(query, source=source, limit=100):
        sid = hit["session_id"]
        chains = cache.setdefault(sid, _chains(store, sid))
        chain = next((c for c in chains if c[0]["id"] <= hit["message_id"] <= c[-1]["id"]), None)
        if chain is None:
            continue
        item = _describe(store, sid, chain)
        if item["ref"] not in out:
            if len(out) >= limit:
                continue
            out[item["ref"]] = item | {"match": hit["snippet"], "matches": 0}
        out[item["ref"]]["matches"] += 1
    return list(out.values())


def remove(store, refs: list[str], *, yes: bool = False) -> dict:
    """Show what `refs` name; with `yes`, erase it."""
    picked: dict[str, tuple[str, list[dict]]] = {}
    items: list[dict] = []
    for ref in refs:
        m = REF_RE.match(ref)
        sess = store.get_session(m[1]) if m else None
        if not sess:
            return {"ok": False, "error": f"No such conversation: {ref}"}
        voice = sess["source"] == "voice"
        if voice != bool(m[2]):
            return {"ok": False, "error": f"{ref}: " + ("name a stretch of the voice chat, as `kb-tool forget WORDS` lists it"
                                                       if voice else "only the voice chat is removed in parts")}
        if sess["status"] == "running":
            return {"ok": False, "error": f"{ref} is working right now; stop it first."}
        msgs = [x for x in store.list_messages(m[1], limit=1_000_000, include_compacted=True)
                if not voice or int(m[2]) <= x["id"] <= int(m[3])]
        if not msgs and voice:
            return {"ok": False, "error": f"Nothing left in {ref}"}
        picked[ref] = (m[1], msgs)
        item = _describe(store, m[1], msgs) if msgs else {"ref": ref, "title": sess["title"], "source": sess["source"], "messages": 0}
        items.append(item | {"subagents": 0 if voice else len(store.subagent_chats(m[1]))})
    if not yes:
        return {"ok": True, "removed": False, "conversations": items}

    kept = []
    for ref, (sid, msgs) in picked.items():
        sess = store.get_session(sid)
        if sess["source"] == "voice":
            turns = {str((m.get("meta") or {}).get("turn_id") or "") for m in msgs} - {""}
            # The working copy first: a sync in between must find the turns gone or noted.
            store.forget_messages(sid, [m["id"] for m in msgs], turns)
            from .livekit_agent import history
            history.remove(turns)
        else:
            if sess["source"] != "harness":
                kept.append(f"{sess['source']}'s own transcript of \"{sess['title']}\" ({sess['external_id']})")
            elif store.harness_run_ids(sid):
                kept.append(f"{sess['adapter']}'s own transcript of \"{sess['title']}\" ({', '.join(sorted(store.harness_run_ids(sid)))})")
            for sub in store.subagent_chats(sid):
                store.delete_session(sub, permanent=True)
            store.delete_session(sid, permanent=True)
    return {"ok": True, "removed": True, "conversations": items, "scrubbed": _scrub(store.db_path), "kept": kept}


def _scrub(db: Path) -> bool:
    """Rewrite the file without the deleted text. False if the database was busy."""
    conn = sqlite3.connect(str(db), timeout=15, isolation_level=None)
    try:
        conn.execute("INSERT INTO messages_fts(messages_fts) VALUES('optimize')")
        conn.execute("VACUUM")
        return conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0] == 0
    except sqlite3.OperationalError:
        return False
    finally:
        conn.close()
