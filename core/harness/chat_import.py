"""Historical session importer across all local AI CLI stores (Phase 4).

Imports prior sessions read-only and idempotently into `harness.db` + FTS5
so `kb-tool recall`, Pi's `kb_recall`, `/api/chat-search`, and the UI search box
can search everything that predates the current harness DB.

Supported sources:
  - `claude`   : ~/.claude/projects/**/*.jsonl (main + subagents by default)
  - `opencode` : ~/.local/share/opencode/opencode.db (SQLite, read-only)
  - `agy`      : ~/.gemini/antigravity/brain/*/.system_generated/logs/transcript.jsonl
  - `agy-cli`  : ~/.gemini/antigravity-cli/brain/*/.system_generated/logs/transcript.jsonl
  - `gemini`   : ~/.gemini/tmp/**/chats/*.json (and *.jsonl)
  - `pi`       : ~/.pi/agent/sessions/**/*.jsonl
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sqlite3
import tempfile
from pathlib import Path
from typing import Any, Iterator

ALL_SOURCES = ("claude", "opencode", "agy", "agy-cli", "gemini", "pi", "voice")

_HARNESS_PREFIX_RE = re.compile(r"^\[KB-HARNESS [A-Z]+\][^\n]*\n*", re.M)


def _ts_from_any(val: Any, fallback_mtime: float | None = None) -> str:
    if isinstance(val, str) and val.strip():
        return val.strip()
    if isinstance(val, (int, float)) and val > 0:
        # Handle milliseconds vs seconds epoch
        sec = val / 1000.0 if val > 1e11 else float(val)
        try:
            return dt.datetime.fromtimestamp(sec, tz=dt.timezone.utc).isoformat()
        except (OSError, OverflowError, ValueError):
            pass
    if fallback_mtime:
        try:
            return dt.datetime.fromtimestamp(fallback_mtime, tz=dt.timezone.utc).isoformat()
        except (OSError, OverflowError, ValueError):
            pass
    return dt.datetime.now(dt.timezone.utc).isoformat()


def _extract_text_content(content: Any) -> str:
    """Extract clean human-readable text from string or block-list message payloads."""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                if item.strip():
                    parts.append(item.strip())
            elif isinstance(item, dict):
                itype = str(item.get("type") or "").lower()
                if itype in ("text", "input_text", "output_text", ""):
                    t = item.get("text") or item.get("content")
                    if isinstance(t, str) and t.strip():
                        parts.append(t.strip())
        return "\n\n".join(parts).strip()
    if isinstance(content, dict):
        for k in ("text", "content", "message", "response"):
            v = content.get(k)
            if isinstance(v, str) and v.strip():
                return v.strip()
    return ""


def _derive_title(messages: list[dict[str, Any]], fallback: str) -> str:
    for m in messages:
        if m.get("role") == "user":
            txt = _HARNESS_PREFIX_RE.sub("", str(m.get("content") or "")).strip()
            for ln in txt.splitlines():
                s = ln.strip().lstrip("#>-* ").strip()
                if s and not s.startswith("[") and len(s) >= 4:
                    return s[:96]
    return fallback[:96]


def _workspace_from_cwd(cwd: str) -> str:
    low = (cwd or "").lower()
    if "agent_knowledgebase" in low:
        return "kb"
    if cwd:
        return Path(cwd).name[:40] or "external"
    return "external"


def _is_scratch(cwd: str) -> bool:
    if not cwd:
        return False
    here = os.path.realpath(cwd)
    return any(here == t or here.startswith(t + os.sep)
               for t in {os.path.realpath(p) for p in (tempfile.gettempdir(), "/tmp", "/var/folders")})


# ---- 1. Claude Code (~/.claude/projects/**/*.jsonl) ----

def iter_claude_sessions(root: Path, *, include_subagents: bool = True, since: float = 0) -> Iterator[dict[str, Any]]:
    if not root.is_dir():
        return
    for path in sorted(root.rglob("*.jsonl")):
        is_sub = "subagents" in path.parts
        if is_sub and not include_subagents:
            continue
        messages: list[dict[str, Any]] = []
        model = ""
        cwd = ""
        slug = ""
        first_ts = ""
        last_ts = ""
        mtime = path.stat().st_mtime
        if mtime < since:
            continue
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as fh:
                for ln in fh:
                    ln = ln.strip()
                    if not ln:
                        continue
                    try:
                        rec = json.loads(ln)
                    except ValueError:
                        continue
                    rtype = rec.get("type")
                    if not cwd and isinstance(rec.get("cwd"), str):
                        cwd = rec["cwd"]
                    if not slug and isinstance(rec.get("slug"), str):
                        slug = rec["slug"]
                    if rtype not in ("user", "assistant"):
                        continue
                    msg = rec.get("message")
                    if not isinstance(msg, dict):
                        continue
                    if not model and isinstance(msg.get("model"), str):
                        model = msg["model"]
                    text = _extract_text_content(msg.get("content"))
                    if not text:
                        continue
                    ts = _ts_from_any(rec.get("timestamp"), mtime)
                    if not first_ts:
                        first_ts = ts
                    last_ts = ts
                    role = "user" if rtype == "user" else "assistant"
                    messages.append({
                        "role": role,
                        "content": text,
                        "created_at": ts,
                        "meta": {"imported": True, "source": "claude", "subagent": is_sub},
                    })
        except OSError:
            continue
        if not messages:
            continue
        rel_id = path.relative_to(root).with_suffix("").as_posix()
        prefix = "[subagent] " if is_sub else ""
        title = prefix + _derive_title(messages, slug or path.stem)
        yield {
            "source": "claude",
            "external_id": rel_id,
            "title": title,
            "adapter": "claude",
            "model": model,
            "workspace_id": _workspace_from_cwd(cwd),
            "cwd": cwd,
            "created_at": first_ts or _ts_from_any(None, mtime),
            "updated_at": last_ts or _ts_from_any(None, mtime),
            "messages": messages,
        }


# ---- 2. OpenCode (~/.local/share/opencode/opencode.db) ----

def iter_opencode_sessions(db_path: Path, *, since: float = 0) -> Iterator[dict[str, Any]]:
    if not db_path.is_file():
        return
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=10.0)
        conn.row_factory = sqlite3.Row
    except sqlite3.OperationalError:
        try:
            conn = sqlite3.connect(f"file:{db_path}?mode=ro&immutable=1", uri=True, timeout=10.0)
            conn.row_factory = sqlite3.Row
        except sqlite3.OperationalError:
            return

    try:
        sess_rows = conn.execute(
            "SELECT id, title, directory, model, time_created, time_updated FROM session ORDER BY time_created ASC"
        ).fetchall()
        for s in sess_rows:
            sid = s["id"]
            if (s["time_updated"] or s["time_created"] or 0) < since * 1000:
                continue
            msg_rows = conn.execute(
                "SELECT id, time_created, data FROM message WHERE session_id = ? ORDER BY time_created ASC, id ASC",
                (sid,),
            ).fetchall()
            if not msg_rows:
                continue
            part_rows = conn.execute(
                "SELECT message_id, data FROM part WHERE session_id = ? ORDER BY time_created ASC, id ASC",
                (sid,),
            ).fetchall()
            parts_by_msg: dict[str, list[str]] = {}
            for pr in part_rows:
                try:
                    pd = json.loads(pr["data"] or "{}")
                except ValueError:
                    continue
                if pd.get("type") == "text":
                    t = str(pd.get("text") or "").strip()
                    if t:
                        parts_by_msg.setdefault(pr["message_id"], []).append(t)

            messages: list[dict[str, Any]] = []
            model = str(s["model"] or "")
            for mr in msg_rows:
                try:
                    md = json.loads(mr["data"] or "{}")
                except ValueError:
                    md = {}
                role_raw = str(md.get("role") or "assistant").lower()
                role = "user" if role_raw == "user" else "assistant"
                if not model and isinstance(md.get("model"), dict):
                    pid = md["model"].get("providerID") or ""
                    mid = md["model"].get("modelID") or ""
                    model = f"{pid}/{mid}".strip("/")
                text = "\n\n".join(parts_by_msg.get(mr["id"], [])).strip()
                if not text:
                    continue
                messages.append({
                    "role": role,
                    "content": text,
                    "created_at": _ts_from_any(mr["time_created"]),
                    "meta": {"imported": True, "source": "opencode"},
                })
            if not messages:
                continue
            title = str(s["title"] or "").strip() or _derive_title(messages, f"OpenCode {sid[:10]}")
            yield {
                "source": "opencode",
                "external_id": sid,
                "title": title,
                "adapter": "opencode",
                "model": model,
                "workspace_id": _workspace_from_cwd(str(s["directory"] or "")),
                "cwd": str(s["directory"] or ""),
                "created_at": _ts_from_any(s["time_created"]),
                "updated_at": _ts_from_any(s["time_updated"] or s["time_created"]),
                "messages": messages,
            }
    finally:
        conn.close()


# ---- 3 & 4. Antigravity Desktop & CLI (transcript.jsonl) ----

def iter_agy_sessions(brain_root: Path, *, source: str = "agy", since: float = 0) -> Iterator[dict[str, Any]]:
    if not brain_root.is_dir():
        return
    for tx in sorted(brain_root.glob("*/.system_generated/logs/transcript.jsonl")):
        cid = tx.parents[2].name
        mtime = tx.stat().st_mtime
        if mtime < since:
            continue
        messages: list[dict[str, Any]] = []
        model = ""
        first_ts = ""
        last_ts = ""
        try:
            with open(tx, "r", encoding="utf-8", errors="ignore") as fh:
                for ln in fh:
                    ln = ln.strip()
                    if not ln:
                        continue
                    try:
                        rec = json.loads(ln)
                    except ValueError:
                        continue
                    rtype = str(rec.get("type") or "").upper()
                    if rtype == "USER_INPUT":
                        role = "user"
                    elif rtype == "PLANNER_RESPONSE":
                        role = "assistant"
                    else:
                        continue
                    if not model and isinstance(rec.get("model"), str):
                        model = rec["model"]
                    text = _extract_text_content(rec.get("content"))
                    if not text:
                        continue
                    ts = _ts_from_any(rec.get("created_at"), mtime)
                    if not first_ts:
                        first_ts = ts
                    last_ts = ts
                    messages.append({
                        "role": role,
                        "content": text,
                        "created_at": ts,
                        "meta": {"imported": True, "source": source},
                    })
        except OSError:
            continue
        if not messages:
            continue
        title = _derive_title(messages, f"{source} {cid[:10]}")
        yield {
            "source": source,
            "external_id": cid,
            "title": title,
            "adapter": "agy",
            "model": model,
            "workspace_id": "kb",
            "created_at": first_ts or _ts_from_any(None, mtime),
            "updated_at": last_ts or _ts_from_any(None, mtime),
            "messages": messages,
        }


# ---- 5. Gemini CLI (~/.gemini/tmp/**/chats/*.json) ----

def iter_gemini_cli_sessions(tmp_root: Path, *, since: float = 0) -> Iterator[dict[str, Any]]:
    if not tmp_root.is_dir():
        return
    files = sorted(list(tmp_root.rglob("chats/*.json")) + list(tmp_root.rglob("chats/*.jsonl")))
    for path in files:
        mtime = path.stat().st_mtime
        if mtime < since:
            continue
        messages: list[dict[str, Any]] = []
        model = ""
        first_ts = ""
        last_ts = ""
        sess_id = path.stem
        try:
            raw = path.read_text(encoding="utf-8", errors="ignore").strip()
            if not raw:
                continue
            if path.suffix == ".json":
                data = json.loads(raw)
                if isinstance(data, dict):
                    sess_id = str(data.get("sessionId") or path.stem)
                    raw_msgs = data.get("messages") or []
                elif isinstance(data, list):
                    raw_msgs = data
                else:
                    raw_msgs = []
            else:
                raw_msgs = []
                for ln in raw.splitlines():
                    try:
                        raw_msgs.append(json.loads(ln))
                    except ValueError:
                        continue
        except (OSError, ValueError):
            continue

        for m in raw_msgs:
            if not isinstance(m, dict):
                continue
            mtype = str(m.get("type") or m.get("role") or "").lower()
            if mtype in ("user", "human"):
                role = "user"
            elif mtype in ("gemini", "assistant", "model"):
                role = "assistant"
            else:
                continue
            if not model and isinstance(m.get("model"), str):
                model = m["model"]
            text = _extract_text_content(m.get("content") if "content" in m else m.get("text"))
            if not text:
                continue
            ts = _ts_from_any(m.get("timestamp"), mtime)
            if not first_ts:
                first_ts = ts
            last_ts = ts
            messages.append({
                "role": role,
                "content": text,
                "created_at": ts,
                "meta": {"imported": True, "source": "gemini"},
            })
        if not messages:
            continue
        title = _derive_title(messages, f"Gemini {sess_id[:12]}")
        yield {
            "source": "gemini",
            "external_id": path.relative_to(tmp_root).as_posix(),
            "title": title,
            "adapter": "gemini",
            "model": model,
            "workspace_id": "kb",
            "created_at": first_ts or _ts_from_any(None, mtime),
            "updated_at": last_ts or _ts_from_any(None, mtime),
            "messages": messages,
        }


# ---- 6. Pi (~/.pi/agent/sessions/**/*.jsonl) ----

def iter_pi_sessions(pi_root: Path, *, since: float = 0) -> Iterator[dict[str, Any]]:
    if not pi_root.is_dir():
        return
    for path in sorted(pi_root.rglob("*.jsonl")):
        mtime = path.stat().st_mtime
        if mtime < since:
            continue
        messages: list[dict[str, Any]] = []
        model = ""
        cwd = ""
        sess_id = path.stem
        first_ts = ""
        last_ts = ""
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as fh:
                for ln in fh:
                    ln = ln.strip()
                    if not ln:
                        continue
                    try:
                        rec = json.loads(ln)
                    except ValueError:
                        continue
                    rtype = rec.get("type")
                    if rtype == "session":
                        sess_id = str(rec.get("id") or sess_id)
                        cwd = str(rec.get("cwd") or cwd)
                        if not first_ts:
                            first_ts = _ts_from_any(rec.get("timestamp"), mtime)
                    elif rtype == "model_change":
                        prov = str(rec.get("provider") or "")
                        mid = str(rec.get("modelId") or "")
                        if mid:
                            model = f"{prov}/{mid}".strip("/")
                    elif rtype == "message":
                        msg = rec.get("message")
                        if not isinstance(msg, dict):
                            continue
                        mrole = str(msg.get("role") or "").lower()
                        if mrole not in ("user", "assistant"):
                            continue
                        text = _extract_text_content(msg.get("content"))
                        if not text:
                            continue
                        ts = _ts_from_any(rec.get("timestamp") or msg.get("timestamp"), mtime)
                        if not first_ts:
                            first_ts = ts
                        last_ts = ts
                        messages.append({
                            "role": mrole,
                            "content": text,
                            "created_at": ts,
                            "meta": {"imported": True, "source": "pi"},
                        })
        except OSError:
            continue
        if not messages:
            continue
        title = _derive_title(messages, f"Pi {sess_id[:12]}")
        yield {
            "source": "pi",
            "external_id": path.relative_to(pi_root).with_suffix("").as_posix(),
            "title": title,
            "adapter": "pi",
            "model": model,
            "workspace_id": _workspace_from_cwd(cwd),
            "cwd": cwd,
            "created_at": first_ts or _ts_from_any(None, mtime),
            "updated_at": last_ts or _ts_from_any(None, mtime),
            "messages": messages,
        }


def iter_voice_sessions(path: Path) -> Iterator[dict[str, Any]]:
    """Import General & Command exchanges from KB Assistant's `voice_history.json`.

    Exchanges with `route == 'chat'` are skipped because those turns are already
    persisted directly as native sessions in `harness.db`.
    """
    if not path.is_file():
        return
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    exchanges = data.get("exchanges") if isinstance(data, dict) else None
    if not isinstance(exchanges, list):
        return
    messages: list[dict[str, Any]] = []
    first_ts = ""
    last_ts = ""
    mtime = path.stat().st_mtime
    for ex in exchanges:
        if not isinstance(ex, dict):
            continue
        route = str(ex.get("route") or "general")
        if route == "chat":
            continue
        ts = _ts_from_any(ex.get("t"), mtime)
        if not first_ts:
            first_ts = ts
        last_ts = ts
        you = str(ex.get("you") or "").strip()
        assistant = str(ex.get("hermes") or "").strip()
        tid = str(ex.get("id") or "")
        if you:
            messages.append({
                "role": "user",
                "content": you,
                "created_at": ts,
                "meta": {"imported": True, "source": "voice", "route": route, "turn_id": tid},
            })
        if assistant:
            messages.append({
                "role": "assistant",
                "content": assistant,
                "created_at": ts,
                "meta": {"imported": True, "source": "voice", "route": route, "turn_id": tid},
            })
    if not messages:
        return
    yield {
        "source": "voice",
        "external_id": "voice-assistant-general",
        "title": "Voice Assistant (General)",
        "adapter": "voice",
        "model": "gemini-voice",
        "workspace_id": "kb",
        "created_at": first_ts or _ts_from_any(None, mtime),
        "updated_at": last_ts or _ts_from_any(None, mtime),
        "messages": messages,
    }


def default_source_paths(home: Path | None = None) -> dict[str, Path]:
    h = home or Path.home()
    cfg_dir = Path(os.environ.get("KB_HARNESS_CONFIG_DIR") or (h / ".config" / "kb-harness"))
    return {
        "claude": h / ".claude" / "projects",
        "opencode": h / ".local" / "share" / "opencode" / "opencode.db",
        "agy": h / ".gemini" / "antigravity" / "brain",
        "agy-cli": h / ".gemini" / "antigravity-cli" / "brain",
        "gemini": h / ".gemini" / "tmp",
        "pi": h / ".pi" / "agent" / "sessions",
        "voice": Path(os.environ.get("KB_VOICE_HISTORY") or (cfg_dir / "voice_history.json")),
    }


def runs_by_itself(config_dir: Path, maintenance: dict[str, Any]) -> bool:
    """Whether the server imports chats in the background: as `import_chats` says, and when it isn't
    set, only in the default settings folder. A test server on a throwaway folder would otherwise
    copy the user's real chats into it."""
    choice = maintenance.get("import_chats")
    if choice is not None:
        return bool(choice)
    return Path(config_dir).resolve() == (Path.home() / ".config" / "kb-harness").resolve()


def import_all_sessions(
    store: Any,
    *,
    sources: list[str] | None = None,
    include_subagents: bool = True,
    dry_run: bool = False,
    source_paths: dict[str, Path] | None = None,
    since: float = 0,
    skip_ids: set[str] | None = None,
    skip_scratch: bool = False,
) -> dict[str, Any]:
    """Import historical sessions from selected external CLI stores into `store`.

    The harness's own background import (server.py) passes `since` (only chats changed after that
    time, epoch seconds), `skip_ids` (CLI sessions the harness ran, already stored as its chats) and
    `skip_scratch` (chats started in a temporary folder, such as test runs).
    """
    paths = default_source_paths()
    if source_paths:
        paths.update(source_paths)

    selected = list(ALL_SOURCES) if not sources or "all" in sources else [s for s in sources if s in ALL_SOURCES]
    summary: dict[str, dict[str, int]] = {}
    totals = {"sessions_found": 0, "inserted": 0, "updated": 0, "unchanged": 0, "messages": 0}

    for src in selected:
        src_stats = {"sessions_found": 0, "inserted": 0, "updated": 0, "unchanged": 0, "messages": 0}
        if src == "claude":
            it = iter_claude_sessions(paths["claude"], include_subagents=include_subagents, since=since)
        elif src == "opencode":
            it = iter_opencode_sessions(paths["opencode"], since=since)
        elif src == "agy":
            it = iter_agy_sessions(paths["agy"], source="agy", since=since)
        elif src == "agy-cli":
            it = iter_agy_sessions(paths["agy-cli"], source="agy-cli", since=since)
        elif src == "gemini":
            it = iter_gemini_cli_sessions(paths["gemini"], since=since)
        elif src == "pi":
            it = iter_pi_sessions(paths["pi"], since=since)
        elif src == "voice":
            it = iter_voice_sessions(paths["voice"])
        else:
            continue

        for sess in it:
            if skip_ids and Path(sess["external_id"]).name in skip_ids:
                continue
            if skip_scratch and _is_scratch(str(sess.get("cwd") or "")):
                continue
            src_stats["sessions_found"] += 1
            if dry_run:
                src_stats["messages"] += len(sess["messages"])
                continue
            res = store.upsert_imported_session(
                source=sess["source"],
                external_id=sess["external_id"],
                title=sess["title"],
                adapter=sess["adapter"],
                model=sess["model"],
                workspace_id=sess["workspace_id"],
                created_at=sess["created_at"],
                updated_at=sess["updated_at"],
                messages=sess["messages"],
            )
            act = res.get("action")
            if act in ("inserted", "updated", "unchanged"):
                src_stats[act] += 1
            src_stats["messages"] += int(res.get("messages") or 0)

        summary[src] = src_stats
        for k in totals:
            totals[k] += src_stats[k]

    return {
        "ok": True,
        "dry_run": dry_run,
        "include_subagents": include_subagents,
        "sources": selected,
        "totals": totals,
        "by_source": summary,
    }
