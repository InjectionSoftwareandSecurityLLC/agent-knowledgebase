"""Server side of the disk watchdog (`disk_watchdog.py`).

- Checks free space every few seconds. When a halt turns on (seen here or by any agent's hook),
  it stops every running turn and whatever those turns started, and tells each chat.
- While halted: queued messages and auto-resumes wait, and agents whose tools can't be hooked
  don't start. A message the maintainer sends still starts a turn, limited to checks and cleanup.
- Only the signed-in maintainer clears the halt (`POST /api/disk/resume`, the banner's button), and
  only their stored yes deletes anything (`POST /api/disk/clean` -> disk_cleanup.py).
- Tells a chat what its turn left in the temp folders, and clears the harness's own stale files.
"""
from __future__ import annotations

import asyncio
import os
import signal
import time

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field

from . import disk_cleanup, disk_watchdog
from .adapters.base import RUNNING_PROCS
from .capabilities import adapter_matrix
from .ops_api import descendants, process_table

POLL_SECONDS = 10
KILL_GRACE_SECONDS = 4.0
SELF_CLEAN_SECONDS = 6 * 3600


class CleanRequest(BaseModel):
    approve: list[str] = Field(default_factory=list, max_length=200)
    reject: list[str] = Field(default_factory=list, max_length=200)


def halted() -> bool:
    return disk_watchdog.status(by="harness")["halted"]


def tools_are_hooked(adapter_id: str) -> bool:
    """Whether this agent's tool calls pass through the watchdog before they run."""
    return (adapter_matrix().get(adapter_id) or {}).get("disk_watchdog", "").startswith("pre_hook")


def refuse_if_unhooked(adapter_id: str) -> None:
    if halted() and not tools_are_hooked(adapter_id):
        raise HTTPException(status_code=423, detail=(
            "Disk halt: this agent's tools can't be limited to cleanup. Switch the chat to Claude, "
            "OpenCode, Gemini CLI or Pi for the cleanup review, or clear the halt first."))


def leftover_note(found: list[dict]) -> str:
    items = "; ".join(f"{f['path']} ({f['size_mb']} MB)" for f in found[:8])
    return ("[KB-HARNESS CLEANUP] These appeared in the temp folders while your last turn ran: " + items +
            ". Remove the ones you created, unless they're meant to be permanent; leave other chats' files alone.")


async def stop_turns(hub, st: dict) -> list[str]:
    """Stop every turn that began before the halt, and the processes those turns started."""
    since = float(st.get("halted_ts") or 0) or time.time()
    sids = [sid for sid, buf in list(hub.active_buffers.items())
            if hub.is_running(sid) and float(buf.get("started_at") or 0) <= since]
    if not sids:
        return []
    table = await asyncio.to_thread(process_table)
    started: dict[int, str] = {}
    for sid in sids:
        root = RUNNING_PROCS.get(sid)
        if root in table and root in descendants(os.getpid(), table):
            started.update({pid: table[pid]["command"] for pid in descendants(root, table) if pid in table})
    tasks = [hub.active_tasks[sid] for sid in sids if sid in hub.active_tasks]
    for sid in sids:
        await hub.cancel_turn(sid)
    await asyncio.wait(tasks, timeout=KILL_GRACE_SECONDS)
    # A build or download can outlive the agent that ran it; it is what fills the disk.
    for sig in (signal.SIGTERM, signal.SIGKILL):
        now = await asyncio.to_thread(process_table)
        left = [pid for pid, cmd in started.items() if (now.get(pid) or {}).get("command") == cmd]
        if not left:
            break
        for pid in left:
            try:
                os.kill(pid, sig)
            except (ProcessLookupError, PermissionError):
                pass
        await asyncio.sleep(1.5)
    note = (f"**Stopped by the disk watchdog.** {st['free_gb']} GB free; the floor is {st['halt_gb']:g} GB. "
            "Every agent is halted until you've reviewed a cleanup: ask any chat for the disk review, or open "
            "it from the banner. After you press Resume, tell this chat to continue.")
    for sid in sids:
        saved = hub._safe_add_message(sid, "assistant", note, meta={"disk_halt": True})
        if saved is not None:
            await hub.broadcast(sid, {"type": "assistant_message", "message": saved})
    return sids


class DiskWatch:
    def __init__(self, hub):
        self.hub = hub
        self._was_halted = False
        self._cleaned_at = 0.0
        self.job: dict = {}  # the approved cleanup running now, or the last one's results
        self.leftovers: dict[str, list[dict]] = {}  # chat -> what its last turn left behind

    async def tick(self) -> dict:
        st = await asyncio.to_thread(disk_watchdog.status, None, True, "harness")
        if st["halted"] and not self._was_halted:
            self._was_halted = True
            await stop_turns(self.hub, st)
        elif not st["halted"] and self._was_halted:
            self._was_halted = False
            await self.release_queue()
        if time.monotonic() - self._cleaned_at > SELF_CLEAN_SECONDS or not self._cleaned_at:
            self._cleaned_at = time.monotonic()
            await asyncio.to_thread(disk_watchdog.self_clean)
        return st

    async def loop(self) -> None:
        while True:
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception:
                pass
            await asyncio.sleep(POLL_SECONDS)

    async def release_queue(self) -> None:
        """Send what waited in the queues (cleared in the banner, or in a terminal)."""
        for sid, queue in list(self.hub.queued_prompts.items()):
            if queue and not self.hub.is_running(sid):
                item = queue.pop(0)
                await self.hub.broadcast(sid, {"type": "queue_updated", "session_id": sid, "queue": list(queue)})
                asyncio.create_task(self.hub._start_queued(sid, item))

    async def clean(self, ids: list[str]) -> None:
        before = disk_watchdog.status(by="cleanup")["free_gb"]
        try:
            results = await asyncio.to_thread(disk_cleanup.run, ids)
        except Exception as exc:
            results = [{"id": "", "ok": False, "message": str(exc)[:300]}]
        self.job = {"running": False, "results": results, "before_gb": before,
                    "after_gb": disk_watchdog.status(by="cleanup")["free_gb"]}

    async def check_leftovers(self, sid: str, before: set[str]) -> None:
        try:
            found = await asyncio.to_thread(disk_watchdog.leftovers, before)
        except Exception:
            return
        if not found:
            self.leftovers.pop(sid, None)
            return
        self.leftovers[sid] = found
        names = ", ".join(f"{os.path.basename(f['path'])} ({f['size_mb']} MB)" for f in found[:3])
        await self.hub.broadcast(sid, {"type": "status", "text": f"Left in the temp folder during this turn: {names}"})

    def take_note(self, sid: str) -> str:
        found = [f for f in self.leftovers.pop(sid, []) if os.path.lexists(f["path"])]
        return leftover_note(found) if found else ""


def register(app, hub, cfg, require_auth) -> DiskWatch:
    watch = DiskWatch(hub)
    hub.disk = watch

    @app.get("/api/disk")
    async def api_disk(request: Request):
        require_auth(request, cfg.data["auth"])
        st = await asyncio.to_thread(disk_watchdog.status, None, True, "harness")
        return {**st, "pending": len(disk_cleanup.pending()), "job": watch.job}

    @app.post("/api/disk/clean")
    async def api_disk_clean(body: CleanRequest, request: Request):
        """The maintainer's yes and no: stored first, then the approved items are deleted."""
        require_auth(request, cfg.data["auth"], check_csrf=True)
        if watch.job.get("running"):
            raise HTTPException(status_code=409, detail="A cleanup is already running.")
        watch.job = {"running": True}
        ids: list[str] = []
        try:
            ids = await asyncio.to_thread(disk_cleanup.decide, body.approve, body.reject, "maintainer:harness")
        except OSError as exc:
            raise HTTPException(status_code=507, detail=f"Couldn't store the approval, so nothing was deleted: {exc}") from exc
        finally:
            if not ids:
                watch.job = {}
        if ids:
            watch.task = asyncio.create_task(watch.clean(ids))
        return {"approved": ids, "job": watch.job}

    @app.get("/api/disk/review")
    async def api_disk_review(request: Request, deep: bool = False):
        require_auth(request, cfg.data["auth"])
        return await asyncio.to_thread(disk_watchdog.review, deep)

    @app.post("/api/disk/resume")
    async def api_disk_resume(request: Request):
        require_auth(request, cfg.data["auth"], check_csrf=True)
        res = await asyncio.to_thread(disk_watchdog.resume, "maintainer:harness")
        if not res["ok"]:
            raise HTTPException(status_code=409, detail=res["message"])
        await watch.tick()
        return res

    return watch
