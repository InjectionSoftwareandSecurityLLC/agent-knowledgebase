"""Talk to every agent: open, read, write to and stop any agent of a chat, at any depth.

A chat's agents are a tree: the lead (the chat itself), the subagents it starts, the ones those start,
and agents started with `kb-tool delegate` on any CLI. People reach them in the page (static/agents.js),
the voice assistant through its tools, and scripts with `kb-tool agents`; all three end up here.

    GET  /api/sessions/{sid}/agents                    the tree
    GET  /api/sessions/{sid}/agents/{aid}?v=V          its chat ({"same": true} if V is still current)
    POST /api/sessions/{sid}/agents/{aid}/message      {"text"}
    POST /api/sessions/{sid}/agents/{aid}/stop
    POST /api/sessions/{sid}/agents/{aid}/to-lead      its last answer goes to the main chat
    POST /api/sessions/{sid}/say                       {"prompt"}: to the lead, without stopping it

How a message arrives:
- running Claude subagent: agent_inbox_hook.py (a real user turn; the agent then finishes its job);
- running lead or delegated Claude agent: typed into its live input (LiveControl);
- running delegated agent on another CLI: its turn is stopped and resumed with the message (subagent.py);
- finished agent: it goes on in a chat of its own, with its whole memory. Those chats are kept out of
  the chat list and show up as part of the agent.
A message that a running agent was too late to take is never dropped: the agent is continued with it.

Files live in <config>/agents (private): inbox/ and taken/ (messages), runs/<id>/ (delegated agents),
rpc/ (requests from kb-tool). Everything read from a transcript is shown as text, never as HTML.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
import re
import secrets
import shutil
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import HTTPException, Request
from pydantic import BaseModel

from .agent_inbox_hook import CARRY_ON, ID_RE

MAX_TEXT = 8000          # Claude Code caps hook text at 10,000 characters
MAX_ENTRIES = 400
MAX_OUTPUT = 4000
MAX_TRANSCRIPT = 8 * 1024 * 1024
KEEP_DAYS = 14
RPC_TIMEOUT = 20.0
HOOK_TURN_RE = re.compile(r"^Stop hook feedback:\n", re.M)
MESSAGE_RE = re.compile(r"(?:^|\n\n)(The user wrote in this chat:|Relayed to this chat by ([^\n]{1,200}):)\n")


class LiveControl:
    """The way into a running turn. The adapter reads it; put() says False once the turn can't take more."""

    def __init__(self) -> None:
        self._items: asyncio.Queue[dict] = asyncio.Queue()
        self.closed = False
        self.ready = False  # set by an adapter that reads it
        self.detach = False  # stopping for a restart: an adapter with durable jobs leaves them for the next start

    def put(self, item: dict) -> bool:
        if self.closed or not self.ready:
            return False
        self._items.put_nowait(item)
        return True

    async def get(self) -> dict:
        return await self._items.get()

    def empty(self) -> bool:
        return self._items.empty()

    def close(self) -> None:
        self.closed = True


def _clip(text: str, limit: int = MAX_OUTPUT) -> str:
    text = str(text or "")
    return text if len(text) <= limit else text[:limit] + f"\n… [{len(text) - limit} more characters]"


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    os.replace(tmp, path)


# ---------------------------------------------------------------- messages waiting for an agent


class Inbox:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        for name in ("inbox", "taken", "runs", "rpc"):
            (self.root / name).mkdir(parents=True, mode=0o700, exist_ok=True)

    def put(self, agent_id: str, text: str, relay: str = "") -> str:
        if not ID_RE.match(agent_id):
            raise ValueError("bad agent id")
        mid = f"{time.time_ns()}-{secrets.token_hex(3)}"
        _write_json(self.root / "inbox" / f"{agent_id}.{mid}.json",
                    {"id": mid, "agent": agent_id, "text": text, "relay": relay, "at": time.time()})
        return mid

    def waiting(self, agent_id: str) -> list[dict]:
        files = sorted((self.root / "inbox").glob(f"{agent_id}.*.json")) if ID_RE.match(agent_id) else []
        return [m for m in map(_read_json, files) if m.get("text")]

    def take(self, agent_id: str, mid: str = "") -> list[dict]:
        """Claim messages (all, or one). Whoever renames the file has it, so none is given twice."""
        out = []
        for msg in self.waiting(agent_id):
            if mid and msg["id"] != mid:
                continue
            name = f"{agent_id}.{msg['id']}.json"
            try:
                os.rename(self.root / "inbox" / name, self.root / "taken" / name)
            except OSError:
                continue
            out.append(msg)
        return out

    def is_waiting(self, agent_id: str, mid: str) -> bool:
        return (self.root / "inbox" / f"{agent_id}.{mid}.json").exists()

    def prune(self) -> None:
        old = time.time() - KEEP_DAYS * 86400
        for folder in ("taken", "rpc", "runs"):
            for path in (self.root / folder).iterdir():
                with contextlib.suppress(OSError):
                    if path.stat().st_mtime < old:
                        shutil.rmtree(path) if path.is_dir() else path.unlink()


# ---------------------------------------------------------------- Claude Code's own subagent files


def claude_projects() -> Path:
    base = os.environ.get("CLAUDE_CONFIG_DIR", "").strip()
    return (Path(base) if base else Path.home() / ".claude") / "projects"


def claude_agent_files(backend_sid: str) -> dict[str, Path]:
    """{agent id: transcript} for one Claude Code session."""
    if not ID_RE.match(backend_sid or ""):
        return {}
    out = {}
    for path in claude_projects().glob(f"*/{backend_sid}/subagents/agent-*.jsonl"):
        aid = path.stem[len("agent-"):]
        if ID_RE.match(aid):
            out[aid] = path
    return out


def claude_nodes(backend_sid: str) -> list[dict]:
    out = []
    for aid, path in claude_agent_files(backend_sid).items():
        meta = _read_json(path.with_name(f"agent-{aid}.meta.json"))
        parent = str(meta.get("parentAgentId") or "")
        with contextlib.suppress(OSError):
            stat = path.stat()
            out.append({
                "id": aid, "parent": parent if ID_RE.match(parent) else "", "kind": "claude",
                "label": str(meta.get("description") or meta.get("agentType") or "Subagent")[:160],
                "type": str(meta.get("agentType") or ""), "model": str(meta.get("model") or ""),
                "state": "finished" if meta.get("finished") else "stopped",
                "call": str(meta.get("toolUseId") or ""), "started": getattr(stat, "st_birthtime", stat.st_ctime),
                "updated": stat.st_mtime, "file": str(path),
            })
    return out


def _blocks(content: Any) -> list[dict]:
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []


def _person_messages(text: str) -> list[dict] | None:
    """The messages inside a turn made by agent_inbox_hook.as_turn, or None if it isn't one."""
    body = HOOK_TURN_RE.sub("", text, count=1).strip()
    if not body.endswith(CARRY_ON) or not MESSAGE_RE.match(body):
        return None
    body = body[: -len(CARRY_ON)].rstrip()
    marks = list(MESSAGE_RE.finditer(body))
    return [{
        "who": "relay" if m.group(2) else "you", "by": m.group(2) or "",
        "text": body[m.end(): marks[i + 1].start() if i + 1 < len(marks) else len(body)].strip(),
    } for i, m in enumerate(marks)]


def claude_entries(path: Path) -> list[dict]:
    """A subagent's transcript as chat entries: brief, its words, its tool steps, and what a person wrote."""
    from .adapters.base import tool_result_text, tool_step

    try:
        size = path.stat().st_size
        with open(path, "rb") as fh:
            if size > MAX_TRANSCRIPT:
                fh.seek(size - MAX_TRANSCRIPT)
                fh.readline()
            lines = fh.read().decode("utf-8", errors="replace").splitlines()
    except OSError:
        return []
    out: list[dict] = []
    steps: dict[str, dict] = {}
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        kind = row.get("type") if isinstance(row, dict) else None
        if kind not in ("user", "assistant"):
            continue
        at = str(row.get("timestamp") or "")
        for blk in _blocks((row.get("message") or {}).get("content")):
            btype = blk.get("type")
            if kind == "assistant" and btype == "text" and str(blk.get("text") or "").strip():
                out.append({"who": "agent", "text": _clip(blk["text"], 40_000), "at": at})
            elif kind == "assistant" and btype == "tool_use":
                data = tool_step(str(blk.get("id") or ""), str(blk.get("name") or "tool"), blk.get("input")).data
                entry = {"who": "tool", "id": data["id"], "label": data["label"], "state": "active",
                         "detail": data.get("detail") or "", "output": "", "at": at}
                steps[data["id"]] = entry
                out.append(entry)
            elif kind == "user" and btype == "tool_result":
                entry = steps.get(str(blk.get("tool_use_id") or ""))
                if entry:
                    entry["state"] = "error" if blk.get("is_error") else "done"
                    entry["output"] = _clip(tool_result_text(blk.get("content")))
            elif kind == "user" and btype == "text" and str(blk.get("text") or "").strip():
                text = str(blk["text"])
                theirs = _person_messages(text) if row.get("isMeta") else None
                if theirs:
                    out.extend({**m, "at": at} for m in theirs)
                elif not row.get("isMeta"):
                    out.append({"who": "lead", "text": _clip(text, 20_000), "at": at})
    return out[-MAX_ENTRIES:]


def last_model(path: Path) -> str:
    model = ""
    with contextlib.suppress(OSError), open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if '"assistant"' not in line:
                continue
            with contextlib.suppress(ValueError, AttributeError):
                found = str((json.loads(line).get("message") or {}).get("model") or "")
                model = found if found.startswith("claude-") else model
    return model


def clone_as_session(path: Path) -> str:
    """Copy a subagent's transcript into a Claude Code session of its own and return the new id.

    The CLI has no command to resume a subagent by itself. Its transcript has the same format as a
    session's, apart from the marks removed here.
    """
    new = str(uuid.uuid4())
    dest = path.parent.parent.parent / f"{new}.jsonl"
    fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as out, open(path, encoding="utf-8") as src:
        for line in src:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if not isinstance(row, dict):
                continue
            row.pop("agentId", None)
            if "sessionId" in row:
                row["sessionId"] = new
            if "isSidechain" in row:
                row["isSidechain"] = False
            out.write(json.dumps(row) + "\n")
    return new


# ---------------------------------------------------------------- agents started with `kb-tool delegate`


class Run:
    """One delegated agent, written by its own process (subagent.py) and read by the server."""

    def __init__(self, root: Path, run_id: str) -> None:
        self.id = run_id
        self.dir = Path(root) / "runs" / run_id
        self.meta: dict = {}

    def start(self, **meta: Any) -> None:
        self.meta = {"id": self.id, "pid": os.getpid(), "state": "running", "started": time.time(), **meta}
        self.save()

    def save(self, **changes: Any) -> None:
        self.meta.update(changes, updated=time.time())
        _write_json(self.dir / "meta.json", self.meta)

    def add(self, entry: dict) -> None:
        with open(self.dir / "events.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"at": time.time(), **entry}) + "\n")

    def ask_stop(self, agent_id: str = "") -> None:
        _write_json(self.dir / f"stop.{agent_id or self.id}.json", {"at": time.time()})

    def stops(self) -> list[str]:
        out = []
        for path in self.dir.glob("stop.*.json"):
            out.append(path.name.split(".")[1])
            with contextlib.suppress(OSError):
                path.unlink()
        return out


def _alive(pid: Any) -> bool:
    try:
        os.kill(int(pid), 0)
    except (OSError, TypeError, ValueError):
        return False
    return True


def run_nodes(root: Path, session_id: str) -> list[dict]:
    out = []
    for path in (Path(root) / "runs").glob("*/meta.json"):
        meta = _read_json(path)
        if not meta or meta.get("session") != session_id or meta.get("id") != path.parent.name:
            continue
        running = meta.get("state") == "running" and _alive(meta.get("pid"))
        node = {
            "id": meta["id"], "parent": str(meta.get("parent") or ""), "kind": "delegated",
            "label": str(meta.get("label") or "Delegated agent")[:160], "type": str(meta.get("adapter") or ""),
            "model": str(meta.get("model") or ""), "call": "",
            "state": "running" if running else "stopped" if meta.get("state") == "running" else str(meta.get("state")),
            "started": meta.get("started"), "updated": meta.get("updated"), "file": str(path.parent / "events.jsonl"),
            "run": {k: meta.get(k) for k in ("adapter", "model", "backend_session_id", "workspace", "mode")},
        }
        out.append(node)
        if meta.get("adapter") == "claude":
            for sub in claude_nodes(str(meta.get("backend_session_id") or "")):
                sub["parent"] = sub["parent"] or node["id"]
                sub["owner"] = node["id"]
                if running and sub["state"] != "finished":
                    sub["state"] = "running"
                out.append(sub)
    return out


def run_entries(path: Path) -> list[dict]:
    out: list[dict] = []
    steps: dict[str, dict] = {}
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("who") == "tool" and row.get("id") in steps:
            steps[row["id"]].update(row)
        elif row.get("who") == "agent" and out and out[-1]["who"] == "agent":
            out[-1]["text"] += row.get("text") or ""
        else:
            out.append(row)
            if row.get("who") == "tool":
                steps[row.get("id")] = row
    return out[-MAX_ENTRIES:]


# ---------------------------------------------------------------- the service


class MessageRequest(BaseModel):
    text: str


class SayRequest(BaseModel):
    prompt: str


class AgentChats:
    def __init__(self, hub, store, config_dir: Path) -> None:
        self.hub = hub
        self.store = store
        self.root = Path(config_dir) / "agents"
        self.inbox = Inbox(self.root)
        self._tasks: set[asyncio.Task] = set()
        self._continuing: dict[tuple[str, str], asyncio.Lock] = {}

    # ---- the tree

    def nodes(self, session_id: str) -> list[dict]:
        found: dict[str, dict] = {}
        self._collect(session_id, "", found, 0)
        for node in found.values():
            if node["parent"] not in found:
                node["parent"] = ""
        order: list[dict] = []

        def add(parent: str, depth: int) -> None:
            kids = [n for n in found.values() if n["parent"] == parent and "depth" not in n]
            for node in sorted(kids, key=lambda n: n.get("started") or 0):
                node["depth"] = depth
                order.append(node)
                add(node["id"], depth + 1)

        add("", 1)
        return order

    def _collect(self, sid: str, above: str, found: dict[str, dict], level: int) -> None:
        sess = self.store.get_session(sid)
        if not sess or level > 8:
            return
        running = self.hub.is_running(sid)
        live = ((self.hub.active_buffers.get(sid) or {}).get("agents") or {}) if running else {}
        batch: list[dict] = []
        if sess["adapter"] == "claude" or self.store.backend_ids(sid):
            for backend in dict.fromkeys([*self.store.backend_ids(sid), sess.get("backend_session_id") or ""]):
                batch += claude_nodes(backend)
        known = {n["id"] for n in batch}
        by_call = {n["call"]: n["id"] for n in batch if n["call"]}
        for aid, info in live.items():
            if aid not in known:  # started a moment ago, not written to disk yet
                batch.append({"id": aid, "parent": by_call.get(info.get("parent_call") or "", ""), "kind": "claude",
                              "label": info.get("label") or "Subagent", "type": info.get("type") or "", "model": "",
                              "state": info["state"], "call": info.get("call") or "", "started": info.get("started"),
                              "updated": info.get("started"), "file": ""})
        for node in batch:
            if node["id"] in live:
                node["state"] = live[node["id"]]["state"]
        batch += run_nodes(self.root, sid)
        for node in batch:
            if node["id"] in found:
                continue
            node["parent"] = node["parent"] or above
            node["session"] = sid
            found[node["id"]] = node
        for child in self.store.child_sessions(sid):
            node = found.get(child["parent_agent"])
            if node:
                node["chat"] = child["id"]
                if self.hub.is_running(child["id"]):
                    node["state"] = "running"
                self._collect(child["id"], node["id"], found, level + 1)

    def find(self, session_id: str, agent_id: str) -> dict:
        node = next((n for n in self.nodes(session_id) if n["id"] == agent_id), None)
        if not node:
            raise HTTPException(status_code=404, detail="There is no such agent in this chat.")
        return node

    @staticmethod
    def public(node: dict) -> dict:
        return {k: node.get(k) for k in ("id", "parent", "depth", "kind", "label", "type", "model", "state", "call",
                                         "started", "updated", "chat")}

    # ---- its chat

    def entries(self, node: dict) -> list[dict]:
        out: list[dict] = []
        if node["file"]:
            out = run_entries(Path(node["file"])) if node["kind"] == "delegated" else claude_entries(Path(node["file"]))
        if node.get("chat"):
            out.append({"who": "mark", "text": "It had finished. From here you talk to it directly."})
            for m in self.store.list_messages(node["chat"], limit=300, include_compacted=True):
                meta = m.get("meta") or {}
                if meta.get("agent_history") or meta.get("compacted_summary"):
                    continue
                for s in meta.get("steps") or []:
                    if not s.get("parent"):
                        out.append({"who": "tool", "id": s.get("id"), "label": s.get("label"), "state": s.get("state"),
                                    "detail": s.get("detail") or "", "output": s.get("output") or "", "at": m["created_at"]})
                who = "agent" if m["role"] == "assistant" else "relay" if meta.get("relay") else "you"
                out.append({"who": who, "by": meta.get("relay") or "", "text": m["content"], "at": m["created_at"]})
            buf = self.hub.active_buffers.get(node["chat"])
            if buf:
                out += [{"who": "tool", "id": s.get("id"), "label": s.get("label"), "state": s.get("state"),
                         "detail": s.get("detail") or "", "output": s.get("output") or ""}
                        for s in buf.get("steps") or [] if not s.get("parent")]
                if (buf.get("seg") or "").strip():
                    out.append({"who": "agent", "text": buf["seg"], "live": True})
        out += [{"who": "relay" if m.get("relay") else "you", "by": m.get("relay") or "", "text": m["text"],
                 "waiting": True} for m in self.inbox.waiting(node["id"])]
        return out[-MAX_ENTRIES:]

    def read(self, session_id: str, agent_id: str, version: str = "") -> dict:
        node = self.find(session_id, agent_id)
        entries = self.entries(node)
        tag = str(hash((node["state"], json.dumps(entries, sort_keys=True, default=str))))
        if version and version == tag:
            return {"same": True, "v": tag}
        trail, at = [], node
        by_id = {n["id"]: n for n in self.nodes(session_id)}
        while at:
            trail.insert(0, {"id": at["id"], "label": at["label"]})
            at = by_id.get(at["parent"]) if len(trail) < 20 else None
        return {"v": tag, "agent": self.public(node), "trail": trail, "entries": entries}

    # ---- writing to it, stopping it

    @staticmethod
    def clean(text: str) -> str:
        text = (text or "").strip()
        if not text:
            raise HTTPException(status_code=400, detail="Write a message first.")
        if len(text) > MAX_TEXT:
            raise HTTPException(status_code=400, detail=f"That message is over {MAX_TEXT} characters. Put long text in a file and name it.")
        return text

    async def tell(self, session_id: str, agent_id: str, text: str, relay: str = "") -> dict:
        text = self.clean(text)
        node = await asyncio.to_thread(self.find, session_id, agent_id)
        if node.get("chat"):
            return await self._tell_chat(node["chat"], text, relay)
        if node["state"] == "running":
            mid = self.inbox.put(agent_id, text, relay)
            task = asyncio.create_task(self._follow(session_id, agent_id, mid))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)
            return {"ok": True, "delivery": "waiting", "detail": "It gets this as soon as its current step ends."}
        return await self._continue(session_id, node, text, relay)

    async def _tell_chat(self, chat: str, text: str, relay: str) -> dict:
        how = await self.hub.deliver(chat, text, {"relay": relay} if relay else None)
        return {"ok": True, "delivery": how, "detail": {
            "live": "Sent. It reads this after its current step.",
            "queued": "It gets this when its current turn ends.",
            "started": "Sent. It's working on it.",
        }[how]}

    async def _follow(self, session_id: str, agent_id: str, mid: str) -> None:
        """See a message to a running agent through: taken, or the agent ended first and is continued with it."""
        while self.inbox.is_waiting(agent_id, mid):
            await asyncio.sleep(0.5)
            try:
                node = await asyncio.to_thread(self.find, session_id, agent_id)
            except HTTPException:
                return
            if node["state"] == "running" and not node.get("chat"):
                continue
            for msg in self.inbox.take(agent_id, mid):
                try:
                    await self._continue(session_id, node, msg["text"], str(msg.get("relay") or ""))
                except Exception as exc:
                    why = exc.detail if isinstance(exc, HTTPException) else str(exc)
                    self.inbox.put(agent_id, msg["text"], str(msg.get("relay") or ""))
                    await self.hub.broadcast(session_id, {
                        "type": "status", "text": f"Your message to \"{node['label']}\" wasn't delivered: {why}"})
            return
        self._tell_lead(session_id, agent_id, mid)

    def _tell_lead(self, session_id: str, agent_id: str, mid: str) -> None:
        """Without this the lead takes what the user asked its subagent for as a mistake in the report."""
        msg = _read_json(self.root / "taken" / f"{agent_id}.{mid}.json")
        node = next((n for n in self.nodes(session_id) if n["id"] == agent_id), None)
        control = self.hub.controls.get(node["session"]) if node else None
        if msg and control:
            who = msg.get("relay") or "the user"
            control.put({"type": "say", "text": (
                f"[KB-HARNESS] For your information, nothing to do: {who} opened the chat of \"{node['label']}\", an agent "
                f"working under you, and sent it the message below. It was meant for that agent, not for you. If a report "
                f"mentions it, or a pause while it was delivered, this is why.\n\n<message>\n{msg['text']}\n</message>")})

    async def _continue(self, session_id: str, node: dict, text: str, relay: str = "") -> dict:
        key = (node["session"], node["id"])
        async with self._continuing.setdefault(key, asyncio.Lock()):
            chat = next((c["id"] for c in self.store.child_sessions(node["session"]) if c["parent_agent"] == node["id"]), "")
            if not chat:
                chat = await asyncio.to_thread(self._open_chat, node)
        for late in self.inbox.take(node["id"]):  # written while it was finishing
            text = f"{late['text']}\n\n{text}"
        return await self._tell_chat(chat, text, relay)

    def _open_chat(self, node: dict) -> str:
        home = self.store.get_session(node["session"]) or {}
        adapter, model, backend, mode = "claude", "", "", home.get("mode") or "edit"
        history: list[dict] = []
        if node["kind"] == "delegated":
            run = node["run"]
            adapter, model, backend = run["adapter"], run["model"] or "", run["backend_session_id"] or ""
            mode = run["mode"] or "plan"
            history = [] if backend else [e for e in self.entries(node) if e["who"] in ("lead", "agent")]
        else:
            if not node["file"] or not Path(node["file"]).is_file():
                raise HTTPException(status_code=409, detail="Its saved chat is gone, so it can't be continued.")
            model = last_model(Path(node["file"])) or node["model"]
            backend = clone_as_session(Path(node["file"]))
        sess = self.store.create_session(
            title=node["label"], workspace_id=home["workspace_id"], adapter=adapter, model=model, mode=mode,
            write_scope=home.get("write_scope") or "", theme=home.get("theme") or "core",
            parent_session=node["session"], parent_agent=node["id"],
        )
        for e in history:
            self.store.add_message(sess["id"], "assistant" if e["who"] == "agent" else "user", e["text"], {"agent_history": True})
        if backend:
            self.store.update_session(sess["id"], backend_session_id=backend)
        return sess["id"]

    async def stop(self, session_id: str, agent_id: str) -> dict:
        node = await asyncio.to_thread(self.find, session_id, agent_id)
        if node["state"] != "running":
            return {"ok": True, "detail": "It isn't running."}
        if node.get("chat"):
            await self.hub.cancel_turn(node["chat"])
        elif node["kind"] == "delegated":
            Run(self.root, agent_id).ask_stop()
        elif node.get("owner"):
            Run(self.root, node["owner"]).ask_stop(agent_id)
        else:
            control = (self.hub.controls or {}).get(node["session"])
            if not control or not control.put({"type": "stop_agent", "id": agent_id}):
                raise HTTPException(status_code=409, detail="It can't be stopped on its own right now. Stop the whole turn instead.")
        return {"ok": True, "detail": "Stopping it."}

    async def to_lead(self, session_id: str, agent_id: str) -> dict:
        node = await asyncio.to_thread(self.find, session_id, agent_id)
        entries = await asyncio.to_thread(self.entries, node)
        answer = next((e["text"] for e in reversed(entries) if e["who"] == "agent" and not e.get("live")), "")
        if not answer:
            raise HTTPException(status_code=409, detail="It hasn't answered yet.")
        text = f"I talked to your subagent \"{node['label']}\" after it reported. Its latest answer:\n\n{answer}"
        await self.hub.deliver(session_id, text)
        return {"ok": True, "detail": "Sent to the main chat."}

    # ---- for programs on this machine (kb-tool agents, the voice assistant)

    def overview(self, session_id: str = "") -> list[dict]:
        rows = [self.store.get_session(session_id)] if session_id else self.store.list_sessions(20)
        out = []
        for sess in filter(None, rows):
            agents = [self.public(n) for n in self.nodes(sess["id"])]
            if agents or session_id:
                out.append({"session": sess["id"], "title": sess["title"], "running": self.hub.is_running(sess["id"]),
                            "agents": agents})
        return out

    def match(self, name: str, session_id: str = "") -> tuple[str, dict]:
        """The one agent meant by an id or (part of) a label; the running, then the newest one wins."""
        want = " ".join((name or "").lower().split())
        if not want:
            raise HTTPException(status_code=400, detail="Say which agent.")
        found = [(c["session"], a) for c in self.overview(session_id) for a in c["agents"]
                 if want == a["id"].lower() or want in a["label"].lower()]
        if not found:
            raise HTTPException(status_code=404, detail=f"No agent matches \"{name}\".")
        exact = [f for f in found if want in (f[1]["id"].lower(), f[1]["label"].lower())] or found
        live = [f for f in exact if f[1]["state"] == "running"] or exact
        if len({f[1]["label"] for f in live}) > 1:
            names = ", ".join(sorted({f[1]["label"] for f in live})[:6])
            raise HTTPException(status_code=409, detail=f"More than one agent matches: {names}.")
        return max(live, key=lambda f: f[1].get("started") or 0)

    async def run_command(self, req: dict) -> dict:
        """{"op": list|show|tell|stop, "agent", "session", "text", "relay"} from kb-tool or the voice bridge."""
        op, sid = str(req.get("op") or "list"), str(req.get("session") or "")
        try:
            if op == "list":
                return {"ok": True, "chats": await asyncio.to_thread(self.overview, sid)}
            session, agent = await asyncio.to_thread(self.match, str(req.get("agent") or ""), sid)
            who = {"agent": agent["label"], "id": agent["id"], "session": session, "state": agent["state"]}
            if op == "show":
                res = await asyncio.to_thread(self.read, session, agent["id"])
                last = max(1, min(int(req.get("last") or 20), MAX_ENTRIES))
                return {"ok": True, **who, "entries": res["entries"][-last:]}
            if op == "tell":
                return {**who, **await self.tell(session, agent["id"], str(req.get("text") or ""), str(req.get("relay") or ""))}
            if op == "stop":
                return {**who, **await self.stop(session, agent["id"])}
            return {"ok": False, "error": f"Unknown action: {op}"}
        except HTTPException as exc:
            return {"ok": False, "error": str(exc.detail)}

    async def rpc_loop(self) -> None:
        folder = self.root / "rpc"
        await asyncio.to_thread(self.inbox.prune)
        while True:
            for path in sorted(folder.glob("*.request.json")):
                req = _read_json(path)
                with contextlib.suppress(OSError):
                    path.unlink()
                if req and time.time() - float(req.get("at") or 0) < RPC_TIMEOUT:
                    task = asyncio.create_task(self._answer(folder / path.name.replace(".request.", ".reply."), req))
                    self._tasks.add(task)
                    task.add_done_callback(self._tasks.discard)
            await asyncio.sleep(0.2)

    async def _answer(self, reply: Path, req: dict) -> None:
        try:
            res = await self.run_command(req)
        except Exception as exc:
            res = {"ok": False, "error": str(exc)[:300]}
        await asyncio.to_thread(_write_json, reply, res)


def ask_harness(config_dir: Path, req: dict, timeout: float = RPC_TIMEOUT) -> dict:
    """`kb-tool agents`: the running harness answers through files only this user can reach."""
    folder = Path(config_dir) / "agents" / "rpc"
    if not folder.is_dir():
        return {"ok": False, "error": "The harness hasn't run here yet."}
    name = secrets.token_hex(8)
    asked, reply = folder / f"{name}.request.json", folder / f"{name}.reply.json"
    _write_json(asked, {**req, "at": time.time()})
    end = time.monotonic() + timeout
    try:
        while time.monotonic() < end:
            if reply.exists():
                return _read_json(reply)
            time.sleep(0.1)
        return {"ok": False, "error": "The harness didn't answer. Is it running?"}
    finally:
        for path in (asked, reply):
            with contextlib.suppress(OSError):
                path.unlink()


def register(app, hub, store, cfg, require_auth) -> AgentChats:
    chats = AgentChats(hub, store, Path(cfg.config_dir))

    def check(request: Request, session_id: str, write: bool = False) -> None:
        require_auth(request, cfg.data["auth"], check_csrf=write)
        if not store.get_session(session_id):
            raise HTTPException(status_code=404, detail="Session not found.")

    @app.get("/api/sessions/{session_id}/agents")
    async def list_agents(session_id: str, request: Request):
        check(request, session_id)
        nodes = await asyncio.to_thread(chats.nodes, session_id)
        return {"agents": [chats.public(n) for n in nodes]}

    @app.get("/api/sessions/{session_id}/agents/{agent_id}")
    async def read_agent(session_id: str, agent_id: str, request: Request, v: str = ""):
        check(request, session_id)
        return await asyncio.to_thread(chats.read, session_id, agent_id, v)

    @app.post("/api/sessions/{session_id}/agents/{agent_id}/message")
    async def message_agent(session_id: str, agent_id: str, body: MessageRequest, request: Request):
        check(request, session_id, write=True)
        return await chats.tell(session_id, agent_id, body.text)

    @app.post("/api/sessions/{session_id}/agents/{agent_id}/stop")
    async def stop_agent(session_id: str, agent_id: str, request: Request):
        check(request, session_id, write=True)
        return await chats.stop(session_id, agent_id)

    @app.post("/api/sessions/{session_id}/agents/{agent_id}/to-lead")
    async def agent_to_lead(session_id: str, agent_id: str, request: Request):
        check(request, session_id, write=True)
        return await chats.to_lead(session_id, agent_id)

    @app.post("/api/sessions/{session_id}/say")
    async def say(session_id: str, body: SayRequest, request: Request):
        check(request, session_id, write=True)
        if not body.prompt.strip():
            raise HTTPException(status_code=400, detail="Write a message first.")
        if not await hub.say(session_id, body.prompt.strip()):
            raise HTTPException(status_code=409, detail="This chat can't take a message mid-turn right now. Queue it instead.")
        return {"ok": True}

    return chats
