"""File-scope write coordinator and serialized git gate for multi-session safety.

Implements core/conventions/maintenance.md:
  - Read-only (`plan`) turns run concurrently with zero locking.
  - Write (`edit`/`auto`) turns scoped to *disjoint* files/subtrees in a workspace
    may run simultaneously (unscoped writes default to `*`, whole-workspace lock).
  - Write turns with *overlapping* scopes queue and take turns; cancellation wakes
    queued waiters immediately and cleans up queue metadata.
  - Git staging, integrity-gating, committing, and pushing are strictly serialized
    against KB writes (without starving git or blocking unrelated project workspaces).
"""
import asyncio
import dataclasses
import os
import posixpath
import subprocess
import sys
import time
from pathlib import Path


def normalize_scope(raw: str) -> list[str]:
    """Parse a comma-separated list of repo-relative paths into normalized scopes.
    Empty scope returns ['*'] (whole-workspace exclusive write)."""
    if not raw or not raw.strip():
        return ["*"]
    parts = []
    for item in raw.split(","):
        p = item.strip().replace("\\", "/").strip("/")
        if not p or p == ".":
            return ["*"]
        p = posixpath.normpath(p)
        if p.startswith(".."):
            return ["*"]
        parts.append(p)
    return parts or ["*"]


def scopes_overlap(a: list[str], b: list[str]) -> bool:
    for sa in a:
        for sb in b:
            if sa == "*" or sb == "*":
                return True
            if sa == sb or sa.startswith(sb + "/") or sb.startswith(sa + "/"):
                return True
    return False


@dataclasses.dataclass
class ActiveWrite:
    session_id: str
    workspace_id: str
    scopes: list[str]
    started_at: float


class ConcurrencyManager:
    """Async coordinator for per-workspace file-scope writes and serialized git ops."""

    def __init__(self, kb_root: Path):
        self.kb_root = Path(kb_root).resolve()
        self._cond = asyncio.Condition()
        self._active_writes: dict[str, ActiveWrite] = {}
        self._git_busy: bool = False
        self._git_waiting: int = 0
        self._queued: dict[str, dict] = {}
        self._gate_lock = asyncio.Lock()
        self._gate_next: asyncio.Task | None = None  # a gate run that hasn't started yet
        self.claims = None  # claims.Registry, set by the server (parallel chats)

    def snapshot(self) -> dict:
        return {
            "git_busy": self._git_busy,
            "active_writes": [
                {
                    "session_id": aw.session_id,
                    "workspace_id": aw.workspace_id,
                    "scopes": aw.scopes,
                    "started_at": aw.started_at,
                }
                for aw in self._active_writes.values()
            ],
            "queued": list(self._queued.values()),
            "parallel": {
                "writing": self.claims.active() if self.claims else [],
                "claims": self.claims.claims() if self.claims else [],
            },
        }

    def _conflicts(self, workspace_id: str, scopes: list[str], exclude_sid: str) -> list[ActiveWrite]:
        hits = []
        for aw in self._active_writes.values():
            if aw.session_id == exclude_sid:
                continue
            if aw.workspace_id != workspace_id:
                continue
            if scopes_overlap(aw.scopes, scopes):
                hits.append(aw)
        return hits

    async def notify_waiters(self) -> None:
        async with self._cond:
            self._cond.notify_all()

    async def acquire_write(
        self,
        session_id: str,
        workspace_id: str,
        raw_scope: str,
        on_wait=None,
        cancel_event: asyncio.Event | None = None,
    ) -> list[str]:
        scopes = normalize_scope(raw_scope)
        waited = False
        try:
            while True:
                pending_wait_info = None
                async with self._cond:
                    if cancel_event and cancel_event.is_set():
                        raise asyncio.CancelledError("Turn cancelled while queued")
                    git_blocks = workspace_id == "kb" and (self._git_busy or self._git_waiting > 0)
                    conflicts = self._conflicts(workspace_id, scopes, session_id)
                    if not git_blocks and not conflicts:
                        self._queued.pop(session_id, None)
                        self._active_writes[session_id] = ActiveWrite(
                            session_id=session_id,
                            workspace_id=workspace_id,
                            scopes=scopes,
                            started_at=time.time(),
                        )
                        return scopes
                    if not waited:
                        waited = True
                        blockers = [aw.session_id for aw in conflicts] or (["git"] if git_blocks else [])
                        pending_wait_info = {
                            "session_id": session_id,
                            "workspace_id": workspace_id,
                            "scopes": scopes,
                            "waiting_on": blockers,
                        }
                        self._queued[session_id] = pending_wait_info

                # Notify caller OUTSIDE self._cond so slow WebSocket/DB I/O never stalls other locks.
                if pending_wait_info is not None and on_wait:
                    await on_wait(pending_wait_info)

                async with self._cond:
                    if cancel_event and cancel_event.is_set():
                        raise asyncio.CancelledError("Turn cancelled while queued")
                    git_blocks = workspace_id == "kb" and (self._git_busy or self._git_waiting > 0)
                    conflicts = self._conflicts(workspace_id, scopes, session_id)
                    if not git_blocks and not conflicts:
                        continue
                    await self._cond.wait()
        finally:
            async with self._cond:
                self._queued.pop(session_id, None)

    async def release_write(self, session_id: str) -> None:
        async with self._cond:
            self._active_writes.pop(session_id, None)
            self._queued.pop(session_id, None)
            self._cond.notify_all()

    async def run_serialized_git(self, fn):
        """Wait for active KB writes to drain (without starvation), then run a KB git op exclusively."""
        async with self._cond:
            self._git_waiting += 1
            try:
                while self._git_busy or any(aw.workspace_id == "kb" for aw in self._active_writes.values()):
                    await self._cond.wait()
                self._git_busy = True
            finally:
                self._git_waiting -= 1
        try:
            return await asyncio.to_thread(fn)
        finally:
            async with self._cond:
                self._git_busy = False
                self._cond.notify_all()

    async def run_kb_post_write_gate(self) -> dict:
        """Deterministic Layer-1 auto-gate after a KB write turn (zero LLM tokens):
        integrity_check.py --quick + setup.sh --check + router description token-budget check.
        One run at a time; turns that end while one is running share the next."""
        if self._gate_next is None:
            self._gate_next = asyncio.create_task(self._run_gate())
        return await asyncio.shield(self._gate_next)

    async def _run_gate(self) -> dict:
        async with self._gate_lock:
            self._gate_next = None  # from here on, a later turn needs a fresh run
            return await asyncio.to_thread(self._gate)

    def _gate(self) -> dict:
        py = str(self.kb_root / ".venv" / "bin" / "python")
        if not os.path.exists(py):
            py = sys.executable
        ic = str(self.kb_root / "core" / "skills" / "integrity" / "integrity_check.py")
        r = subprocess.run([py, "-I", ic, "--quick"], cwd=str(self.kb_root), capture_output=True, text=True)
        out = (r.stdout + "\n" + r.stderr).strip()
        errs = [ln.strip() for ln in out.splitlines() if ln.strip().startswith("✗")]

        install_py = str(self.kb_root / "core" / "skills" / "setup" / "install.py")
        setup_sh = str(self.kb_root / "core" / "skills" / "setup" / "setup.sh")
        if os.path.isfile(install_py):
            rs = subprocess.run([py, "-I", install_py, "--check"], cwd=str(self.kb_root), capture_output=True, text=True)
            if rs.returncode != 0:
                probs = [ln.strip() for ln in (rs.stdout + "\n" + rs.stderr).splitlines() if "PROBLEM" in ln]
                errs.extend(probs or [f"install.py --check exited {rs.returncode}"])
        elif os.path.isfile(setup_sh):
            rs = subprocess.run(["bash", setup_sh, "--check"], cwd=str(self.kb_root), capture_output=True, text=True)
            if rs.returncode != 0:
                probs = [ln.strip() for ln in (rs.stdout + "\n" + rs.stderr).splitlines() if "PROBLEM" in ln]
                errs.extend(probs or [f"setup.sh --check exited {rs.returncode}"])

        ok = r.returncode == 0 and not errs
        ic_summary = out.splitlines()[-1] if out.splitlines() else ""
        if ok:
            summary = ic_summary
        elif errs:
            summary = "; ".join(errs[:3]) + (f" (+{len(errs) - 3} more)" if len(errs) > 3 else "")
        else:
            summary = ic_summary or f"integrity_check exited {r.returncode}"
        return {
            "ok": ok,
            "exit_code": r.returncode,
            "errors": errs[:15],
            "summary": summary,
        }
