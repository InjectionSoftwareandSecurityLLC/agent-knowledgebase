"""Durable step journal for KB harness turns and workflows.

Inspired by pi-durable and Flue: every workflow run is an append-only JSONL
journal on disk (mode 0600 inside a 0700 directory). Each step commits
`step_started` before executing and `step_completed` / `step_failed` before
returning. On resume after a quota stop or crash:
  - Completed steps replay their recorded output without re-running.
  - Interrupted `replay="safe"` steps re-run up to `max_attempts`.
  - Interrupted `replay="unsafe"` steps return an `interrupted` result unless
    `force=True`, preventing blind replay of side effects.
  - `park_signal` / `resolve_signal` let a workflow pause on `[?]` maintainer
    decisions and resume once answered.
  - `request_id` makes run creation idempotent.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import secrets
import time
from pathlib import Path
from typing import Any, Callable

from .config import DEFAULT_CONFIG_DIR, ensure_private_dir


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def default_journal_dir() -> Path:
    env = os.environ.get("KB_JOURNAL_DIR", "").strip()
    if env:
        return ensure_private_dir(Path(env))
    return ensure_private_dir(DEFAULT_CONFIG_DIR / "journals")


def _safe_run_id(run_id: str) -> str:
    cleaned = "".join(ch for ch in (run_id or "") if ch.isalnum() or ch in ("-", "_"))
    if not cleaned:
        raise ValueError("Invalid run_id")
    return cleaned


class SignalPendingError(RuntimeError):
    """Raised when a workflow parks on an unresolved maintainer signal."""

    def __init__(self, run_id: str, signal_name: str, prompt: str):
        super().__init__(f"Run {run_id} waiting on signal '{signal_name}': {prompt}")
        self.run_id = run_id
        self.signal_name = signal_name
        self.prompt = prompt


class StepJournal:
    """Manages durable JSONL workflow runs in `journal_dir`."""

    def __init__(self, journal_dir: Path | str | None = None):
        self.root = ensure_private_dir(Path(journal_dir) if journal_dir else default_journal_dir())
        self._req_index = self.root / "_requests.json"

    def _run_path(self, run_id: str) -> Path:
        return self.root / f"{_safe_run_id(run_id)}.jsonl"

    def _load_req_index(self) -> dict[str, str]:
        if not self._req_index.is_file():
            return {}
        try:
            data = json.loads(self._req_index.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_req_index(self, idx: dict[str, str]) -> None:
        tmp = self._req_index.with_suffix(".tmp")
        tmp.write_text(json.dumps(idx, indent=2) + "\n", encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, self._req_index)

    def append_event(self, run_id: str, event: dict[str, Any]) -> dict[str, Any]:
        rec = {"at": _now_iso(), **event}
        path = self._run_path(run_id)
        line = json.dumps(rec, ensure_ascii=False, default=str) + "\n"
        fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.write(fd, line.encode("utf-8"))
            os.fsync(fd)
        finally:
            os.close(fd)
        return rec

    def read_events(self, run_id: str) -> list[dict[str, Any]]:
        path = self._run_path(run_id)
        if not path.is_file():
            raise FileNotFoundError(f"Journal run not found: {run_id}")
        out: list[dict[str, Any]] = []
        for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
            s = raw.strip()
            if not s:
                continue
            try:
                obj = json.loads(s)
                if isinstance(obj, dict):
                    out.append(obj)
            except json.JSONDecodeError:
                continue
        return out

    def load_run(self, run_id: str) -> dict[str, Any]:
        """Materialize the current state of a run from its committed events."""
        events = self.read_events(run_id)
        state: dict[str, Any] = {
            "run_id": _safe_run_id(run_id),
            "workflow": "",
            "request_id": "",
            "inputs": {},
            "status": "running",
            "created_at": "",
            "updated_at": "",
            "steps": {},
            "step_order": [],
            "signals": {},
            "summary": None,
            "event_count": len(events),
        }
        for ev in events:
            et = ev.get("event")
            at = ev.get("at", "")
            if not state["created_at"]:
                state["created_at"] = at
            state["updated_at"] = at

            if et == "run_created":
                state["workflow"] = str(ev.get("workflow") or "")
                state["request_id"] = str(ev.get("request_id") or "")
                state["inputs"] = ev.get("inputs") or {}
            elif et == "step_started":
                name = str(ev.get("step") or "")
                if name not in state["steps"]:
                    state["step_order"].append(name)
                    state["steps"][name] = {
                        "name": name,
                        "status": "interrupted",
                        "replay": ev.get("replay", "safe"),
                        "attempts": 0,
                        "output": None,
                        "error": "",
                        "duration_s": None,
                    }
                st = state["steps"][name]
                st["status"] = "interrupted"
                st["replay"] = ev.get("replay", st.get("replay", "safe"))
                st["attempts"] = int(st.get("attempts", 0)) + 1
                st["started_at"] = at
            elif et == "step_completed":
                name = str(ev.get("step") or "")
                st = state["steps"].setdefault(name, {"name": name, "attempts": 1})
                if name not in state["step_order"]:
                    state["step_order"].append(name)
                st["status"] = "completed"
                st["output"] = ev.get("output")
                st["error"] = ""
                st["duration_s"] = ev.get("duration_s")
                st["completed_at"] = at
            elif et == "step_failed":
                name = str(ev.get("step") or "")
                st = state["steps"].setdefault(name, {"name": name, "attempts": 1})
                if name not in state["step_order"]:
                    state["step_order"].append(name)
                st["status"] = "failed"
                st["output"] = ev.get("output")
                st["error"] = str(ev.get("error") or "")
                st["duration_s"] = ev.get("duration_s")
                st["failed_at"] = at
            elif et == "signal_parked":
                sig = str(ev.get("signal") or "")
                state["signals"][sig] = {
                    "name": sig,
                    "status": "pending",
                    "prompt": str(ev.get("prompt") or ""),
                    "metadata": ev.get("metadata") or {},
                    "parked_at": at,
                    "value": None,
                }
                state["status"] = "waiting_signal"
            elif et == "signal_resolved":
                sig = str(ev.get("signal") or "")
                srec = state["signals"].setdefault(sig, {"name": sig})
                srec["status"] = "resolved"
                srec["value"] = ev.get("value")
                srec["resolved_at"] = at
                if state["status"] == "waiting_signal" and not any(
                    v.get("status") == "pending" for v in state["signals"].values()
                ):
                    state["status"] = "running"
            elif et == "run_finished":
                state["status"] = str(ev.get("status") or "completed")
                state["summary"] = ev.get("summary")
        return state

    def create_or_resume(
        self,
        workflow: str,
        *,
        request_id: str = "",
        inputs: dict[str, Any] | None = None,
        run_id: str | None = None,
    ) -> "JournalRun":
        if run_id:
            rid = _safe_run_id(run_id)
            if not self._run_path(rid).is_file():
                raise FileNotFoundError(f"Journal run not found: {rid}")
            return JournalRun(self, rid)

        if request_id:
            idx = self._load_req_index()
            existing = idx.get(request_id)
            if existing and self._run_path(existing).is_file():
                return JournalRun(self, existing)

        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
        slug = "".join(ch if ch.isalnum() else "-" for ch in workflow.lower()).strip("-")[:24] or "run"
        suffix = hashlib.sha256(f"{request_id}:{secrets.token_hex(4)}".encode()).hexdigest()[:6]
        rid = f"{stamp}-{slug}-{suffix}"
        self.append_event(rid, {
            "event": "run_created",
            "workflow": workflow,
            "request_id": request_id,
            "inputs": inputs or {},
        })
        if request_id:
            idx = self._load_req_index()
            idx[request_id] = rid
            self._save_req_index(idx)
        return JournalRun(self, rid)

    def resolve_signal(self, run_id: str, signal_name: str, value: Any) -> dict[str, Any]:
        rid = _safe_run_id(run_id)
        self.load_run(rid)  # ensure exists
        self.append_event(rid, {
            "event": "signal_resolved",
            "signal": signal_name,
            "value": value,
        })
        return self.load_run(rid)

    def list_runs(self, limit: int = 20, workflow: str | None = None) -> list[dict[str, Any]]:
        paths = sorted(
            (p for p in self.root.glob("*.jsonl") if not p.name.startswith("_")),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        out: list[dict[str, Any]] = []
        for p in paths:
            try:
                st = self.load_run(p.stem)
            except Exception:
                continue
            if workflow and st.get("workflow") != workflow:
                continue
            out.append({
                "run_id": st["run_id"],
                "workflow": st["workflow"],
                "status": st["status"],
                "created_at": st["created_at"],
                "updated_at": st["updated_at"],
                "steps": {k: v.get("status") for k, v in st["steps"].items()},
                "pending_signals": [k for k, v in st["signals"].items() if v.get("status") == "pending"],
            })
            if len(out) >= limit:
                break
        return out


class JournalRun:
    """Handle for executing steps inside one durable run."""

    def __init__(self, journal: StepJournal, run_id: str):
        self.journal = journal
        self.run_id = run_id

    @property
    def state(self) -> dict[str, Any]:
        return self.journal.load_run(self.run_id)

    def step_do(
        self,
        name: str,
        fn: Callable[[], Any],
        *,
        replay: str = "safe",
        max_attempts: int = 3,
        force: bool = False,
        input_data: dict[str, Any] | None = None,
    ) -> tuple[bool, Any]:
        """Run a step durably. Returns `(replayed, output)`.

        If `name` already completed, returns `(True, recorded_output)`.
        If `name` was interrupted (started, never finished):
          - `replay == "unsafe"` and not `force`: returns `(False, {"status": "interrupted", ...})`.
          - `replay == "safe"`: retries up to `max_attempts`, then raises RuntimeError.
        """
        cur = self.state
        prev = cur["steps"].get(name)
        if prev:
            if prev.get("status") == "completed" and not force:
                return True, prev.get("output")
            if prev.get("status") == "interrupted" and not force:
                if prev.get("replay", replay) != "safe":
                    return False, {
                        "status": "interrupted",
                        "step": name,
                        "replay": "unsafe",
                        "note": "Step was interrupted before committing and is not replay-safe; verify state or re-run with force=True.",
                    }
                if int(prev.get("attempts", 0)) >= max_attempts:
                    err = f"Step '{name}' exceeded crash-loop limit ({max_attempts} attempts)."
                    self.journal.append_event(self.run_id, {
                        "event": "step_failed",
                        "step": name,
                        "error": err,
                    })
                    raise RuntimeError(err)

        self.journal.append_event(self.run_id, {
            "event": "step_started",
            "step": name,
            "replay": replay,
            "input": input_data or {},
        })
        t0 = time.monotonic()
        try:
            out = fn()
        except Exception as exc:
            dur = round(time.monotonic() - t0, 3)
            self.journal.append_event(self.run_id, {
                "event": "step_failed",
                "step": name,
                "error": str(exc),
                "duration_s": dur,
            })
            raise
        dur = round(time.monotonic() - t0, 3)
        # Convention: if fn() returns a dict with {"ok": False}, commit step_failed
        # so resume re-runs it instead of treating a failing check as passed.
        if isinstance(out, dict) and out.get("ok") is False:
            self.journal.append_event(self.run_id, {
                "event": "step_failed",
                "step": name,
                "output": out,
                "error": str(out.get("error") or out.get("summary") or f"Step '{name}' failed"),
                "duration_s": dur,
            })
            return False, out

        self.journal.append_event(self.run_id, {
            "event": "step_completed",
            "step": name,
            "output": out,
            "duration_s": dur,
        })
        return False, out

    def wait_signal(self, signal_name: str, prompt: str, metadata: dict[str, Any] | None = None) -> Any:
        """Return the resolved value for `signal_name`, or park the run and raise SignalPendingError."""
        cur = self.state
        existing = cur["signals"].get(signal_name)
        if existing and existing.get("status") == "resolved":
            return existing.get("value")
        if not existing:
            self.journal.append_event(self.run_id, {
                "event": "signal_parked",
                "signal": signal_name,
                "prompt": prompt,
                "metadata": metadata or {},
            })
        raise SignalPendingError(self.run_id, signal_name, prompt)

    def finish(self, status: str = "completed", summary: dict[str, Any] | None = None) -> dict[str, Any]:
        self.journal.append_event(self.run_id, {
            "event": "run_finished",
            "status": status,
            "summary": summary or {},
        })
        return self.state
