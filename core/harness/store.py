"""SQLite persistence for shared multi-device sessions, messages, and health logs.

Stored outside the KB git repo at `~/.config/kb-harness/harness.db` (mode 600).
Every browser tab or device viewing a session reads and streams from the same
authoritative session record on the hub host.
"""
import contextlib
import datetime as dt
import json
import os
import secrets
import sqlite3
import threading
from pathlib import Path

from .usage import normalize_usage


def utcnow() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


class SessionStore:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_db()

    @contextlib.contextmanager
    def _connect(self):
        conn = sqlite3.connect(str(self.db_path), timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    workspace_id TEXT NOT NULL,
                    adapter TEXT NOT NULL,
                    model TEXT NOT NULL DEFAULT '',
                    mode TEXT NOT NULL DEFAULT 'edit',
                    backend_session_id TEXT NOT NULL DEFAULT '',
                    write_scope TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'idle',
                    theme TEXT NOT NULL DEFAULT 'core',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    meta_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id, id);
                CREATE TABLE IF NOT EXISTS health_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    status TEXT NOT NULL,
                    report_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS resume_queue (
                    session_id TEXT PRIMARY KEY REFERENCES sessions(id) ON DELETE CASCADE,
                    adapter TEXT NOT NULL,
                    model TEXT NOT NULL DEFAULT '',
                    resume_at TEXT NOT NULL,
                    resume_prompt TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    max_attempts INTEGER NOT NULL DEFAULT 4,
                    reason TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'waiting',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
            # Quota fallback: the agent a chat came from while it runs on a stand-in (JSON
            # {adapter, model, until}); empty when the chat is on its own agent.
            cols = {r[1] for r in conn.execute("PRAGMA table_info(sessions)").fetchall()}
            if "primary_json" not in cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN primary_json TEXT NOT NULL DEFAULT ''")
            if "theme" not in cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN theme TEXT NOT NULL DEFAULT 'core'")
            if "source" not in cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN source TEXT NOT NULL DEFAULT 'harness'")
            if "training_ok" not in cols:
                # What the user approved for a model that may train on prompts (server.training_key).
                conn.execute("ALTER TABLE sessions ADD COLUMN training_ok TEXT NOT NULL DEFAULT ''")
            if "external_id" not in cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN external_id TEXT NOT NULL DEFAULT ''")
            if "imported" not in cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN imported INTEGER NOT NULL DEFAULT 0")
            if "archived" not in cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN archived INTEGER NOT NULL DEFAULT 0")
            for col in ("parent_session", "parent_agent"):
                # A finished subagent the user went on talking to (agent_chats.py).
                if col not in cols:
                    conn.execute(f"ALTER TABLE sessions ADD COLUMN {col} TEXT NOT NULL DEFAULT ''")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_parent ON sessions(parent_session)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_source_ext ON sessions(source, external_id)")

            mcols = {r[1] for r in conn.execute("PRAGMA table_info(messages)").fetchall()}
            if "compacted" not in mcols:
                conn.execute("ALTER TABLE messages ADD COLUMN compacted INTEGER NOT NULL DEFAULT 0")

            # What the user erased for good (forget.py), so an import doesn't bring it back: a
            # chat's id in the tool it came from, or a voice exchange's turn id.
            conn.execute("CREATE TABLE IF NOT EXISTS forgotten (kind TEXT NOT NULL, key TEXT NOT NULL, PRIMARY KEY (kind, key))")

            # Phase 4: derived FTS5 index over message text (rebuildable via `kb-tool recall reindex`).
            conn.execute(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(
                    content,
                    session_id UNINDEXED,
                    role UNINDEXED,
                    tokenize='porter unicode61'
                )
                """
            )
            fts_cnt = conn.execute("SELECT count(*) FROM messages_fts").fetchone()[0]
            if fts_cnt == 0:
                msg_cnt = conn.execute("SELECT count(*) FROM messages").fetchone()[0]
                if msg_cnt > 0:
                    conn.execute(
                        """
                        INSERT INTO messages_fts(rowid, content, session_id, role)
                        SELECT id, content, session_id, role FROM messages
                        WHERE meta_json NOT LIKE '%"compacted_summary": true%'
                        """
                    )
        try:
            os.chmod(self.db_path, 0o600)
        except OSError:
            pass

    def create_session(
        self,
        title: str,
        workspace_id: str,
        adapter: str,
        model: str = "",
        mode: str = "edit",
        write_scope: str = "",
        theme: str = "core",
        parent_session: str = "",
        parent_agent: str = "",
    ) -> dict:
        sid = secrets.token_hex(8)
        now = utcnow()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO sessions (id, title, workspace_id, adapter, model, mode, write_scope, status, theme, created_at, updated_at,
                                      parent_session, parent_agent)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'idle', ?, ?, ?, ?, ?)
                """,
                (sid, title.strip() or "New chat", workspace_id, adapter, model, mode, write_scope.strip(), theme or "core", now, now,
                 parent_session, parent_agent),
            )
        return self.get_session(sid)

    def list_sessions(
        self,
        limit: int = 80,
        include_imported: bool = False,
        include_archived: bool = False,
    ) -> list[dict]:
        where: list[str] = ["parent_session = ''"]  # an agent's own chat is reached through its agent
        if not include_imported:
            where.append("imported = 0")
        if not include_archived:
            where.append("archived = 0")
        clause = f"WHERE {' AND '.join(where)} " if where else ""
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM sessions {clause}ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def child_sessions(self, sid: str) -> list[dict]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM sessions WHERE parent_session = ? ORDER BY created_at", (sid,)).fetchall()
        return [dict(r) for r in rows]

    def backend_ids(self, sid: str) -> list[str]:
        """Every Claude Code session this chat has used, oldest first: each holds its own subagents."""
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT json_extract(meta_json, '$.backend_sid') AS b, min(id) FROM messages "
                "WHERE session_id = ? AND role = 'assistant' AND b IS NOT NULL GROUP BY b ORDER BY 2", (sid,)).fetchall()
        return [str(r[0]) for r in rows if r[0]]

    def get_session(self, sid: str) -> dict | None:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM sessions WHERE id = ?", (sid,)).fetchone()
        return dict(row) if row else None

    def update_session(self, sid: str, **fields) -> dict | None:
        allowed = {"title", "workspace_id", "adapter", "model", "mode", "backend_session_id", "write_scope", "status", "primary_json", "theme", "training_ok"}
        clean = {k: v for k, v in fields.items() if k in allowed}
        if not clean:
            return self.get_session(sid)
        clean["updated_at"] = utcnow()
        cols = ", ".join(f"{k} = ?" for k in clean)
        vals = list(clean.values()) + [sid]
        with self._lock, self._connect() as conn:
            conn.execute(f"UPDATE sessions SET {cols} WHERE id = ?", vals)
        return self.get_session(sid)

    def set_session_theme(self, sid: str, theme: str) -> dict | None:
        """Change the chat's UI accent without reordering the session list."""
        with self._lock, self._connect() as conn:
            conn.execute("UPDATE sessions SET theme = ? WHERE id = ?", (theme or "core", sid))
        return self.get_session(sid)

    def set_status(self, sid: str, status: str) -> None:
        """Change the chat's status without reordering the session list."""
        with self._lock, self._connect() as conn:
            conn.execute("UPDATE sessions SET status = ? WHERE id = ?", (status, sid))

    def reset_stale_statuses(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("UPDATE sessions SET status = 'idle' WHERE status IN ('running', 'queued')")

    def archive_session(self, sid: str) -> bool:
        """Soft-delete: hide from the active chats list while keeping messages + FTS5 recall intact."""
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM resume_queue WHERE session_id = ?", (sid,))
            cur = conn.execute("UPDATE sessions SET archived = 1, status = 'idle' WHERE id = ?", (sid,))
            return cur.rowcount > 0

    def unarchive_session(self, sid: str) -> dict | None:
        with self._lock, self._connect() as conn:
            conn.execute("UPDATE sessions SET archived = 0, updated_at = ? WHERE id = ?", (utcnow(), sid))
        return self.get_session(sid)

    def delete_session(self, sid: str, *, permanent: bool = False) -> bool:
        """Archive by default; permanently purge rows + FTS5 entries only when `permanent=True`."""
        if not permanent:
            return self.archive_session(sid)
        runs = self.harness_run_ids(sid)
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT source, external_id FROM sessions WHERE id = ?", (sid,)).fetchone()
            if row and row["source"] == "voice":  # one endless chat: only what was said so far
                conn.execute("INSERT OR IGNORE INTO forgotten SELECT 'turn', json_extract(meta_json, '$.turn_id') FROM messages "
                             "WHERE session_id = ? AND json_extract(meta_json, '$.turn_id') IS NOT NULL", (sid,))
            elif row:
                keys = runs | ({row["external_id"].split("/")[-1]} - {""})
                conn.executemany("INSERT OR IGNORE INTO forgotten VALUES ('chat', ?)", [(k,) for k in keys])
            conn.execute("DELETE FROM messages_fts WHERE session_id = ?", (sid,))
            cur = conn.execute("DELETE FROM sessions WHERE id = ?", (sid,))
            return cur.rowcount > 0

    def subagent_chats(self, sid: str) -> list[str]:
        """Imported chats of the subagents this chat started, at any depth."""
        sess = self.get_session(sid) or {}
        keys = self.harness_run_ids(sid) | ({str(sess.get("external_id") or "").split("/")[-1]} - {""})
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT id, external_id FROM sessions WHERE imported = 1 AND external_id LIKE '%/subagents/%'").fetchall()
        return [r["id"] for r in rows if r["id"] != sid and keys & set(r["external_id"].split("/")[:-1])]

    def forget_messages(self, sid: str, ids: list[int], turns: set[str]) -> None:
        """Erase some messages of the voice chat and note their exchanges (forget.py)."""
        with self._lock, self._connect() as conn:
            conn.executemany("INSERT OR IGNORE INTO forgotten VALUES ('turn', ?)", [(t,) for t in turns])
            conn.executemany("DELETE FROM messages_fts WHERE rowid = ?", [(i,) for i in ids])
            conn.executemany("DELETE FROM messages WHERE session_id = ? AND id = ?", [(sid, i) for i in ids])

    def add_message(
        self,
        sid: str,
        role: str,
        content: str,
        meta: dict | None = None,
        *,
        created_at: str | None = None,
        index_fts: bool = True,
    ) -> dict:
        now = created_at or utcnow()
        meta_obj = meta or {}
        meta_s = json.dumps(meta_obj)
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO messages (session_id, role, content, meta_json, created_at) VALUES (?, ?, ?, ?, ?)",
                (sid, role, content, meta_s, now),
            )
            if created_at is None:
                conn.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (now, sid))
            mid = cur.lastrowid
            if index_fts and content and not meta_obj.get("compacted_summary"):
                conn.execute(
                    "INSERT INTO messages_fts(rowid, content, session_id, role) VALUES (?, ?, ?, ?)",
                    (mid, content, sid, role),
                )
        return {
            "id": mid,
            "session_id": sid,
            "role": role,
            "content": content,
            "meta": meta_obj,
            "compacted": 0,
            "created_at": now,
        }

    def list_messages(self, sid: str, limit: int = 300, include_compacted: bool = False) -> list[dict]:
        with self._lock, self._connect() as conn:
            if include_compacted:
                rows = conn.execute(
                    "SELECT id, session_id, role, content, meta_json, compacted, created_at "
                    "FROM messages WHERE session_id = ? ORDER BY id ASC LIMIT ?",
                    (sid, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id, session_id, role, content, meta_json, compacted, created_at "
                    "FROM messages WHERE session_id = ? AND compacted = 0 ORDER BY id ASC LIMIT ?",
                    (sid, limit),
                ).fetchall()
        out = []
        for r in rows:
            try:
                meta = json.loads(r["meta_json"] or "{}")
            except json.JSONDecodeError:
                meta = {}
            if meta.get("usage"):
                meta["usage"] = normalize_usage(meta["usage"])  # older replies keep their agent's own format
            out.append({
                "id": r["id"],
                "session_id": r["session_id"],
                "role": r["role"],
                "content": r["content"],
                "meta": meta,
                "compacted": int(r["compacted"] or 0),
                "created_at": r["created_at"],
            })
        if not include_compacted:
            # Place any soft-compaction summary right where its folded messages lived.
            out.sort(key=lambda m: (
                int((m.get("meta") or {}).get("covers_up_to_id") or m["id"]),
                0 if (m.get("meta") or {}).get("compacted_summary") else 1,
                m["id"],
            ))
        return out

    def mark_messages_compacted(self, sid: str, message_ids: list[int]) -> int:
        if not message_ids:
            return 0
        placeholders = ",".join("?" for _ in message_ids)
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                f"UPDATE messages SET compacted = 1 WHERE session_id = ? AND id IN ({placeholders})",
                [sid, *message_ids],
            )
            return cur.rowcount

    def get_message(self, sid: str, message_id: int) -> dict | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT id, session_id, role, content, meta_json, created_at FROM messages WHERE session_id = ? AND id = ?",
                (sid, message_id),
            ).fetchone()
        if not row:
            return None
        try:
            meta = json.loads(row["meta_json"] or "{}")
        except json.JSONDecodeError:
            meta = {}
        return {
            "id": row["id"],
            "session_id": row["session_id"],
            "role": row["role"],
            "content": row["content"],
            "meta": meta,
            "created_at": row["created_at"],
        }

    def first_message_after(self, sid: str, after_id: int, role: str) -> dict | None:
        """The first message with `role` after message `after_id` (e.g. a turn's reply)."""
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT id FROM messages WHERE session_id = ? AND id > ? AND role = ? ORDER BY id ASC LIMIT 1",
                (sid, after_id, role),
            ).fetchone()
        return self.get_message(sid, row["id"]) if row else None

    def update_message_meta(self, sid: str, message_id: int, updates: dict) -> None:
        msg = self.get_message(sid, message_id)
        if not msg:
            return
        meta = dict(msg.get("meta") or {})
        meta.update(updates)
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE messages SET meta_json = ? WHERE session_id = ? AND id = ?",
                (json.dumps(meta), sid, message_id),
            )

    def truncate_from_message(self, sid: str, message_id: int, inclusive: bool = True) -> int:
        """Delete messages from `message_id` onward (used by Rewind and Regenerate)."""
        op = ">=" if inclusive else ">"
        now = utcnow()
        with self._lock, self._connect() as conn:
            ids = [
                r[0] for r in conn.execute(
                    f"SELECT id FROM messages WHERE session_id = ? AND id {op} ?", (sid, message_id)
                ).fetchall()
            ]
            if ids:
                ph = ",".join("?" for _ in ids)
                conn.execute(f"DELETE FROM messages_fts WHERE rowid IN ({ph})", ids)
            cur = conn.execute(f"DELETE FROM messages WHERE session_id = ? AND id {op} ?", (sid, message_id))
            # Un-compact any surviving originals if rewind landed inside a previously compacted span.
            conn.execute("UPDATE sessions SET backend_session_id = '', updated_at = ? WHERE id = ?", (now, sid))
            return cur.rowcount

    def fork_session(self, sid: str, up_to_message_id: int | None = None) -> dict | None:
        """Clone a session and its messages (up to an optional message ID) into a fresh branch."""
        src = self.get_session(sid)
        if not src:
            return None
        msgs = [
            m for m in self.list_messages(sid, limit=2000, include_compacted=True)
            if not (m.get("meta") or {}).get("compacted_summary")
        ]
        if up_to_message_id is not None:
            msgs = [m for m in msgs if m["id"] <= up_to_message_id]
        fork_title = f"{src['title']} (fork)"[:80]
        new_sess = self.create_session(
            title=fork_title,
            workspace_id=src["workspace_id"],
            adapter=src["adapter"],
            model=src["model"],
            mode=src["mode"],
            write_scope=src["write_scope"],
            theme=src.get("theme") or "core",
        )
        for m in msgs:
            self.add_message(new_sess["id"], m["role"], m["content"], meta=m.get("meta"))
        return self.get_session(new_sess["id"])

    def export_session_markdown(self, sid: str) -> str | None:
        sess = self.get_session(sid)
        if not sess:
            return None
        msgs = [
            m for m in self.list_messages(sid, limit=5000, include_compacted=True)
            if not (m.get("meta") or {}).get("compacted_summary")
        ]
        lines = [
            f"# {sess['title']}",
            "",
            f"- **Session ID:** `{sess['id']}`",
            f"- **Workspace:** `{sess['workspace_id']}`",
            f"- **Adapter / Model:** `{sess['adapter']}` / `{sess['model'] or 'default'}`",
            f"- **Mode:** `{sess['mode']}`",
            f"- **Updated:** `{sess['updated_at']}`",
            "",
            "---",
            "",
        ]
        for m in msgs:
            role_hdr = "User" if m["role"] == "user" else "Assistant"
            lines.append(f"## {role_hdr} ({m['created_at'][:19]})")
            lines.append("")
            lines.append(m["content"])
            lines.append("")
        return "\n".join(lines)

    def save_health_run(self, report: dict) -> dict:
        now = utcnow()
        status = report.get("status", "unknown")
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO health_runs (status, report_json, created_at) VALUES (?, ?, ?)",
                (status, json.dumps(report), now),
            )
            conn.execute(
                "DELETE FROM health_runs WHERE id NOT IN (SELECT id FROM health_runs ORDER BY id DESC LIMIT 20)"
            )
        return report

    def latest_health_run(self) -> dict | None:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT report_json FROM health_runs ORDER BY id DESC LIMIT 1").fetchone()
        if not row:
            return None
        try:
            return json.loads(row["report_json"])
        except json.JSONDecodeError:
            return None

    # --- Auto-Resume Queue (survives restarts overnight) ---

    def schedule_resume(
        self,
        sid: str,
        adapter: str,
        model: str,
        resume_at: str,
        resume_prompt: str,
        reason: str = "",
        max_attempts: int = 4,
    ) -> dict:
        now = utcnow()
        existing = self.get_resume(sid)
        attempts = int(existing["attempts"]) if existing and existing.get("status") in ("waiting", "resuming") else 0
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO resume_queue (session_id, adapter, model, resume_at, resume_prompt, attempts, max_attempts, reason, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'waiting', ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                  adapter=excluded.adapter,
                  model=excluded.model,
                  resume_at=excluded.resume_at,
                  resume_prompt=excluded.resume_prompt,
                  attempts=excluded.attempts,
                  max_attempts=excluded.max_attempts,
                  reason=excluded.reason,
                  status='waiting',
                  updated_at=excluded.updated_at
                """,
                (sid, adapter, model, resume_at, resume_prompt, attempts, max_attempts, reason, now, now),
            )
        return self.get_resume(sid)

    def get_resume(self, sid: str) -> dict | None:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM resume_queue WHERE session_id = ?", (sid,)).fetchone()
        return dict(row) if row else None

    def list_resume_queue(self, status: str | None = None) -> list[dict]:
        with self._lock, self._connect() as conn:
            if status:
                rows = conn.execute(
                    """
                    SELECT r.*, s.title AS session_title, s.workspace_id
                    FROM resume_queue r
                    JOIN sessions s ON s.id = r.session_id
                    WHERE r.status = ?
                    ORDER BY r.resume_at ASC
                    """,
                    (status,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT r.*, s.title AS session_title, s.workspace_id
                    FROM resume_queue r
                    JOIN sessions s ON s.id = r.session_id
                    ORDER BY r.updated_at DESC
                    LIMIT 30
                    """
                ).fetchall()
        return [dict(r) for r in rows]

    def due_resumes(self, now_iso: str | None = None) -> list[dict]:
        cutoff = now_iso or utcnow()
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM resume_queue WHERE status = 'waiting' AND resume_at <= ? ORDER BY resume_at ASC",
                (cutoff,),
            ).fetchall()
        return [dict(r) for r in rows]

    def mark_resume_status(self, sid: str, status: str, increment_attempt: bool = False) -> dict | None:
        now = utcnow()
        with self._lock, self._connect() as conn:
            if increment_attempt:
                conn.execute(
                    "UPDATE resume_queue SET status = ?, attempts = attempts + 1, updated_at = ? WHERE session_id = ?",
                    (status, now, sid),
                )
            else:
                conn.execute(
                    "UPDATE resume_queue SET status = ?, updated_at = ? WHERE session_id = ?",
                    (status, now, sid),
                )
        return self.get_resume(sid)

    def cancel_resume(self, sid: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM resume_queue WHERE session_id = ?", (sid,))
            return cur.rowcount > 0

    # --- Phase 4: FTS5 Past-Chat Recall & Historical Session Import ---

    @staticmethod
    def _fts_query(raw: str) -> str:
        """Build a safe FTS5 query string from free-form user input."""
        q = (raw or "").strip()
        if not q:
            return ""
        # If user wrote explicit quoted phrase or boolean operators, try as-is first;
        # otherwise quote individual tokens so hyphens/slashes/dots never break FTS5 syntax.
        tokens = [t.strip() for t in q.split() if t.strip()]
        if not tokens:
            return ""
        safe_tokens = ['"' + t.replace('"', '""') + '"' for t in tokens]
        return " ".join(safe_tokens)

    def search_messages(
        self,
        query: str,
        *,
        source: str = "",
        limit: int = 20,
        include_imported: bool = True,
    ) -> list[dict]:
        q_raw = (query or "").strip()
        if not q_raw:
            return []
        fts_q = self._fts_query(q_raw)
        if not fts_q:
            return []
        lim = max(1, min(int(limit), 100))
        where = ["messages_fts MATCH ?"]
        params: list = [fts_q]
        if source:
            where.append("s.source = ?")
            params.append(source.strip())
        if not include_imported:
            where.append("s.imported = 0")
        params.append(lim)
        sql = f"""
            SELECT
                m.id AS message_id,
                m.session_id,
                m.role,
                m.created_at,
                m.compacted,
                s.title AS session_title,
                s.adapter,
                s.model,
                s.source,
                s.external_id,
                s.imported,
                s.archived,
                s.workspace_id,
                snippet(messages_fts, 0, '«', '»', '…', 24) AS snippet,
                bm25(messages_fts) AS rank
            FROM messages_fts
            JOIN messages m ON m.id = messages_fts.rowid
            JOIN sessions s ON s.id = m.session_id
            WHERE {' AND '.join(where)}
            ORDER BY rank ASC, m.id DESC
            LIMIT ?
        """
        with self._lock, self._connect() as conn:
            try:
                rows = conn.execute(sql, params).fetchall()
            except sqlite3.OperationalError:
                return []
        return [
            {
                "message_id": r["message_id"],
                "session_id": r["session_id"],
                "session_title": r["session_title"],
                "role": r["role"],
                "created_at": r["created_at"],
                "compacted": int(r["compacted"] or 0),
                "adapter": r["adapter"],
                "model": r["model"],
                "source": r["source"],
                "external_id": r["external_id"],
                "imported": bool(r["imported"]),
                "archived": bool(r["archived"]),
                "workspace_id": r["workspace_id"],
                "snippet": r["snippet"],
                "rank": round(float(r["rank"] or 0.0), 4),
            }
            for r in rows
        ]

    def rebuild_fts(self) -> dict:
        """Rebuild the derived FTS5 index from the authoritative `messages` table."""
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM messages_fts")
            conn.execute(
                """
                INSERT INTO messages_fts(rowid, content, session_id, role)
                SELECT id, content, session_id, role FROM messages
                WHERE length(trim(content)) > 0
                  AND meta_json NOT LIKE '%"compacted_summary": true%'
                """
            )
            cnt = conn.execute("SELECT count(*) FROM messages_fts").fetchone()[0]
        return {"ok": True, "indexed": int(cnt)}

    def recall_stats(self) -> dict:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT s.source,
                       count(DISTINCT s.id) AS sessions,
                       count(m.id) AS messages
                FROM sessions s
                LEFT JOIN messages m ON m.session_id = s.id
                GROUP BY s.source
                ORDER BY s.source
                """
            ).fetchall()
            fts_cnt = conn.execute("SELECT count(*) FROM messages_fts").fetchone()[0]
        by_source = {
            r["source"]: {"sessions": int(r["sessions"]), "messages": int(r["messages"])}
            for r in rows
        }
        return {
            "ok": True,
            "total_sessions": sum(v["sessions"] for v in by_source.values()),
            "total_messages": sum(v["messages"] for v in by_source.values()),
            "fts_indexed": int(fts_cnt),
            "by_source": by_source,
        }

    def upsert_imported_session(
        self,
        *,
        source: str,
        external_id: str,
        title: str,
        adapter: str,
        model: str,
        workspace_id: str,
        created_at: str,
        updated_at: str,
        messages: list[dict],
    ) -> dict:
        """Idempotently import a historical session + messages into `harness.db` + FTS5.

        Never overwrites native harness sessions. Deduplicates by `(source, external_id)`.

        Adds and updates messages, never deletes them: a source may drop its old messages (the voice
        history keeps only the latest exchanges), and this database is the lasting record. Messages
        are matched by `turn_id` where the source has one, otherwise by their text; a message that
        has grown since the last import is updated in place.
        """
        if not messages:
            return {"action": "skipped_empty", "messages": 0}
        clean_title = (title or f"Imported {source} session").strip()[:120]
        now = utcnow()
        c_at = created_at or now
        u_at = updated_at or c_at

        with self._lock, self._connect() as conn:
            gone = {(r[0], r[1]) for r in conn.execute("SELECT kind, key FROM forgotten")}
            if gone:
                messages = [m for m in messages if ("turn", (m.get("meta") or {}).get("turn_id")) not in gone]
                if not messages or any(("chat", part) in gone for part in external_id.split("/")):
                    return {"action": "forgotten", "messages": 0}
            row = conn.execute(
                "SELECT id, updated_at FROM sessions WHERE source = ? AND external_id = ?",
                (source, external_id),
            ).fetchone()
            if row:
                sid = row["id"]
                stored = conn.execute(
                    "SELECT id, role, content, created_at, json_extract(meta_json, '$.turn_id') AS turn "
                    "FROM messages WHERE session_id = ? ORDER BY id", (sid,)
                ).fetchall()
                action = "unchanged"
            else:
                stored = []
                sid = secrets.token_hex(8)
                conn.execute(
                    """
                    INSERT INTO sessions
                        (id, title, workspace_id, adapter, model, mode, write_scope, status, theme,
                         created_at, updated_at, source, external_id, imported)
                    VALUES (?, ?, ?, ?, ?, 'plan', '', 'idle', 'core', ?, ?, ?, ?, 1)
                    """,
                    (sid, clean_title, workspace_id or "kb", adapter, model, c_at, u_at, source, external_id),
                )
                action = "inserted"

            by_turn = {(r["turn"], r["role"]): r for r in stored if r["turn"]}
            by_text: dict[tuple[str, str], list] = {}
            by_time: dict[tuple[str, str], list] = {}
            for r in stored:
                if not r["turn"]:
                    by_text.setdefault((r["role"], r["content"]), []).append(r)
                    by_time.setdefault((r["role"], r["created_at"]), []).append(r)
            used: set[int] = set()
            fresh: list[tuple[str, str, str, str]] = []
            changed = False
            for m in messages:
                content = str(m.get("content") or "").strip()
                if not content:
                    continue
                role = "user" if m.get("role") == "user" else "assistant"
                m_ts = str(m.get("created_at") or c_at)
                meta = m.get("meta") or {"imported": True, "source": source}
                turn = meta.get("turn_id")
                if turn:
                    old = by_turn.get((turn, role))
                else:
                    old = next((r for r in by_text.get((role, content), []) if r["id"] not in used), None)
                if old is None:
                    fresh.append((role, content, json.dumps(meta), m_ts))
                    continue
                used.add(old["id"])
                if old["content"] != content:
                    self._set_imported_text(conn, sid, old, content)
                    changed = True

            for role, content, meta_s, m_ts in fresh:
                # A message read while it was still being written: same time, and the text goes on.
                grown = next((r for r in by_time.get((role, m_ts), [])
                              if r["id"] not in used and content.startswith(r["content"])), None)
                if grown is not None:
                    used.add(grown["id"])
                    self._set_imported_text(conn, sid, grown, content)
                else:
                    cur = conn.execute(
                        "INSERT INTO messages (session_id, role, content, meta_json, created_at) VALUES (?, ?, ?, ?, ?)",
                        (sid, role, content, meta_s, m_ts),
                    )
                    conn.execute(
                        "INSERT INTO messages_fts(rowid, content, session_id, role) VALUES (?, ?, ?, ?)",
                        (cur.lastrowid, content, sid, role),
                    )
                changed = True
            if row and changed:
                action = "updated"
                conn.execute(
                    "UPDATE sessions SET title = ?, adapter = ?, model = ?, updated_at = ? WHERE id = ?",
                    (clean_title, adapter, model, max(u_at, row["updated_at"] or ""), sid),
                )
            total = conn.execute("SELECT count(*) FROM messages WHERE session_id = ?", (sid,)).fetchone()[0]
        return {"action": action, "session_id": sid, "messages": total}

    @staticmethod
    def _set_imported_text(conn, sid: str, old, content: str) -> None:
        conn.execute("UPDATE messages SET content = ? WHERE id = ?", (content, old["id"]))
        conn.execute("DELETE FROM messages_fts WHERE rowid = ?", (old["id"],))
        conn.execute(
            "INSERT INTO messages_fts(rowid, content, session_id, role) VALUES (?, ?, ?, ?)",
            (old["id"], content, sid, old["role"]),
        )

    def harness_run_ids(self, sid: str = "") -> set[str]:
        """The CLI session ids this harness's own chats (or one of them) have used: those chats are here already."""
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT backend_session_id FROM sessions WHERE imported = 0 AND backend_session_id <> '' AND ? IN ('', id) "
                "UNION SELECT json_extract(meta_json, '$.backend_sid') FROM messages "
                "WHERE json_extract(meta_json, '$.backend_sid') IS NOT NULL AND ? IN ('', session_id)", (sid, sid)
            ).fetchall()
        return {Path(str(r[0])).stem for r in rows}
