"""Command view API: every running agent turn, its subagents and its process tree.

    GET  /api/ops              live turns (all sessions) + other harness child processes
    POST /api/ops/stop/{sid}   stop a turn (same as the chat's Stop)
    POST /api/ops/kill         {"pid": int, "force": bool}  SIGTERM (or SIGKILL) one process

Only processes descended from this server can be signalled, so the view can't be used to
kill anything else on the machine. Process data comes from `ps` (macOS and Linux): full command
lines, plus each shown process's working directory (`lsof`, or /proc on Linux). Each turn also
carries its prompt, workspace path, mode, write scope and backend session id.
"""
from __future__ import annotations

import asyncio
import os
import signal
import subprocess
import time

from fastapi import HTTPException, Request
from pydantic import BaseModel

from .adapters.base import RUNNING_PROCS

MAX_STEPS = 80
MAX_CMD = 8000  # full command lines: the Command view shows exactly what runs


class KillRequest(BaseModel):
    pid: int
    force: bool = False


def _etime_to_seconds(et: str) -> int:
    """ps etime: [[dd-]hh:]mm:ss."""
    days = 0
    if "-" in et:
        d, et = et.split("-", 1)
        days = int(d or 0)
    parts = [int(p or 0) for p in et.split(":")]
    while len(parts) < 3:
        parts.insert(0, 0)
    h, m, s = parts[-3:]
    return days * 86400 + h * 3600 + m * 60 + s


def process_table() -> dict[int, dict]:
    try:
        out = subprocess.run(["ps", "-axo", "pid=,ppid=,etime=,pcpu=,rss=,command="],
                             capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    table: dict[int, dict] = {}
    for line in out.splitlines():
        parts = line.split(None, 5)
        if len(parts) < 6:
            continue
        try:
            pid, ppid = int(parts[0]), int(parts[1])
            table[pid] = {
                "pid": pid, "ppid": ppid, "elapsed": _etime_to_seconds(parts[2]),
                "cpu": float(parts[3]), "rss_mb": round(int(parts[4]) / 1024, 1),
                "command": parts[5][:MAX_CMD],
            }
        except ValueError:
            continue
    return table


def process_cwds(pids: list[int]) -> dict[int, str]:
    """Working directory of each pid (one `lsof` call on macOS; /proc on Linux)."""
    out: dict[int, str] = {}
    if not pids:
        return out
    if os.path.isdir("/proc/self"):
        for pid in pids:
            try:
                out[pid] = os.readlink(f"/proc/{pid}/cwd")
            except OSError:
                pass
        return out
    try:
        res = subprocess.run(["lsof", "-a", "-d", "cwd", "-Fpn", "-p", ",".join(str(p) for p in pids)],
                             capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return out
    cur = None
    for line in res.splitlines():
        if line.startswith("p"):
            try:
                cur = int(line[1:])
            except ValueError:
                cur = None
        elif line.startswith("n") and cur is not None:
            out[cur] = line[1:]
    return out


def _add_cwds(node: dict | None, cwds: dict[int, str]) -> None:
    if not node:
        return
    if node["pid"] in cwds:
        node["cwd"] = cwds[node["pid"]]
    for c in node.get("children") or []:
        _add_cwds(c, cwds)


def _pids(node: dict | None) -> list[int]:
    return [] if not node else [node["pid"]] + [p for c in node.get("children") or [] for p in _pids(c)]


def _children(table: dict[int, dict]) -> dict[int, list[int]]:
    kids: dict[int, list[int]] = {}
    for p in table.values():
        kids.setdefault(p["ppid"], []).append(p["pid"])
    return kids


def _tree(pid: int, table: dict[int, dict], kids: dict[int, list[int]], depth: int = 0) -> dict | None:
    p = table.get(pid)
    if not p or depth > 12:
        return None
    node = dict(p)
    node["children"] = [t for t in (_tree(c, table, kids, depth + 1) for c in sorted(kids.get(pid, []))) if t]
    return node


def descendants(root: int, table: dict[int, dict]) -> set[int]:
    kids = _children(table)
    seen: set[int] = set()
    stack = list(kids.get(root, []))
    while stack:
        pid = stack.pop()
        if pid in seen:
            continue
        seen.add(pid)
        stack.extend(kids.get(pid, []))
    return seen


def _subagents(steps: list[dict]) -> list[dict]:
    """Agent/Task steps, each with the steps whose `parent` is that step's id."""
    out = []
    for s in steps:
        if str(s.get("name", "")).lower() not in ("agent", "task"):
            continue
        sid = s.get("id")
        out.append({
            "id": sid, "label": s.get("label"), "state": s.get("state"), "detail": s.get("detail", ""),
            "output": s.get("output", ""), "steps": [c for c in steps if c.get("parent") == sid][-30:],
        })
    return out


def snapshot(hub, store) -> dict:
    table = process_table()
    kids = _children(table)
    me = os.getpid()
    claimed: set[int] = set()
    turns = []
    # Parallel chats: which files each running chat holds (claims.py), shown on its card.
    held: dict[str, list[dict]] = {}
    reg = getattr(hub, "claims", None)
    if reg is not None:
        try:
            ws_of = {a.get("session"): a.get("workspace") or "" for a in reg.active()}
            for c in reg.claims():
                path, root = c.get("path", ""), ws_of.get(c.get("session"), "")
                rel = os.path.relpath(path, root) if root and path.startswith(root.rstrip("/") + "/") else path
                held.setdefault(c.get("session", ""), []).append({"path": rel, "full": path, "at": c.get("at")})
        except OSError:
            held = {}
    for sid, buf in list(hub.active_buffers.items()):
        sess = store.get_session(sid) or {}
        steps = list(buf.get("steps") or [])
        root = RUNNING_PROCS.get(sid)
        tree = _tree(root, table, kids) if root and root in table else None
        if tree:
            claimed.add(root)
        ws = (hub.cfg.get_workspace(sess.get("workspace_id", "")) if hasattr(hub, "cfg") else None) or {}
        turns.append({
            "session_id": sid,
            "title": sess.get("title") or "Chat",
            "adapter": sess.get("adapter", ""),
            "model": sess.get("model", ""),
            "workspace": sess.get("workspace_id", ""),
            "workspace_name": ws.get("name", ""),
            "workspace_path": ws.get("path", ""),
            "mode": sess.get("mode", ""),
            "write_scope": sess.get("write_scope", ""),
            "backend_session_id": sess.get("backend_session_id", ""),
            "prompt": buf.get("prompt", ""),
            "status": buf.get("status", ""),
            "started_at": buf.get("started_at"),
            "elapsed": round(time.time() - float(buf.get("started_at") or time.time()), 1),
            "steps": [s for s in steps if not s.get("parent")][-MAX_STEPS:],
            "subagents": _subagents(steps),
            "narration": (buf.get("narration") or [])[-5:],
            "current_text": (buf.get("seg") or "")[-800:],
            "usage": buf.get("usage") or {},
            "process": tree,
            "claims": held.get(sid, []),
        })
    # Everything else this server started (terminal shells, helpers) that isn't a live turn.
    other = [t for t in (_tree(c, table, kids) for c in sorted(kids.get(me, [])) if c not in claimed) if t]
    # Where each process runs: one cwd lookup for every pid shown.
    shown = [p for t in turns for p in _pids(t["process"])] + [p for o in other for p in _pids(o)]
    cwds = process_cwds(shown)
    for t in turns:
        _add_cwds(t["process"], cwds)
    for o in other:
        _add_cwds(o, cwds)
    return {"turns": turns, "other": other, "server_pid": me, "at": time.time()}


def register(app, hub, store, cfg, require_auth) -> None:
    @app.get("/api/ops")
    async def api_ops(request: Request):
        require_auth(request, cfg.data["auth"])
        # In a thread: `ps` and `lsof` can hang for seconds, and every chat would stand still with them.
        return await asyncio.to_thread(snapshot, hub, store)

    @app.post("/api/ops/stop/{session_id}")
    async def api_ops_stop(session_id: str, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        return {"ok": await hub.cancel_turn(session_id)}

    @app.post("/api/ops/kill")
    async def api_ops_kill(body: KillRequest, request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        table = await asyncio.to_thread(process_table)
        if body.pid not in descendants(os.getpid(), table):
            raise HTTPException(status_code=403, detail="Only processes started by the harness can be stopped here.")
        try:
            os.kill(body.pid, signal.SIGKILL if body.force else signal.SIGTERM)
        except ProcessLookupError:
            return {"ok": True, "gone": True}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        return {"ok": True}
