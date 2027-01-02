"""Scheduled jobs: "every Sunday at 9, do this", kept across restarts.

A job is one of:
- a **command**: a shell command, run as the harness's agents run theirs (no push, same tool guard). No tokens.
- a **prompt**: a message to an agent, which spends model allowance on every run.
- **health**: the weekly knowledgebase check (built in; no tokens).

Every job has a chat of its own, where its results appear. Jobs are rows in `harness.db`, so the server and
`kb-tool schedule` can both change them, and backups hold them. The server looks every CHECK_S seconds for
jobs that are due. One that was missed (the computer slept, the harness was off, the disk was too full) runs
once, as soon as it can, not once per missed time.

`when` is local time: "sun 09:00", "mon,thu 18:30", "daily 08:00", "weekdays 9am", or "every 6h".
"""
from __future__ import annotations

import asyncio
import contextlib
import datetime as dt
import logging
import os
import re
import secrets
import signal
import sys
import time
from pathlib import Path
from typing import Any

from .adapters.base import PushGuardEnv, RunRequest
from .compaction import should_auto_compact, soft_compact_session
from .kb_api import run_kb_health
from .store import SessionStore, utcnow
from .tool_guard import check_shell_command

logger = logging.getLogger("kb_harness.scheduler")

CHECK_S = 20
COMMAND_TIMEOUT_S = 30 * 60
MAX_FAILURES = 5  # in a row; then the job is paused and its chat says so
MIN_EVERY = dt.timedelta(minutes=5)
OUTPUT_CHARS = 4000
HEALTH_NAME = "Knowledgebase health check"

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
GROUPS = {"daily": range(7), "everyday": range(7), "weekdays": range(5), "weekends": (5, 6)}
WHEN_HELP = 'Use "sun 09:00", "mon,thu 18:30", "daily 08:00", "weekdays 9am" or "every 6h" (m, h or d; at least 5m).'


# ---------------------------------------------------------------- when


def _clock(raw: str) -> tuple[int, int] | None:
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", raw)
    if not m:
        return None
    hour, minute, half = int(m[1]), int(m[2] or 0), m[3]
    if half:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if half == "pm" else 0)
    return (hour, minute) if hour < 24 and minute < 60 else None


def parse_when(raw: str) -> str:
    """The one spelling a schedule is stored in, or ValueError."""
    text = " ".join(raw.lower().replace(" at ", " ").split())
    m = re.fullmatch(r"every (\d{1,5}) ?(m|h|d)(?:in|ins|inutes?|ours?|rs?|ays?)?", text)
    if m:
        if _every(int(m[1]), m[2]) < MIN_EVERY:
            raise ValueError("The shortest interval is 5 minutes.")
        return f"every {int(m[1])}{m[2]}"
    m = re.fullmatch(r"(?:every )?([a-z]+(?: ?, ?[a-z]+)*) (\d.*)", text)
    clock = _clock(m[2].strip()) if m else None
    if not clock:
        raise ValueError(f"Can't read the time {raw!r}. {WHEN_HELP}")
    days: set[int] = set()
    for word in re.split(r" ?, ?", m[1]):
        full = [i for i, d in enumerate(DAYS) if word[:3] == d and
                ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")[i].startswith(word.rstrip("s"))]
        if word in GROUPS or word == "day":
            days.update(GROUPS.get(word, range(7)))
        elif full:
            days.update(full)
        else:
            raise ValueError(f"Can't read the day {word!r}. {WHEN_HELP}")
    name = "daily" if len(days) == 7 else ",".join(DAYS[i] for i in sorted(days))
    return f"{name} {clock[0]:02d}:{clock[1]:02d}"


def _every(n: int, unit: str) -> dt.timedelta:
    return dt.timedelta(**{{"m": "minutes", "h": "hours", "d": "days"}[unit]: n})


def next_run(when: str, after: dt.datetime) -> dt.datetime:
    """The first time after `after` (timezone-aware) that a stored `when` names, in UTC."""
    if when.startswith("every "):
        return (after + _every(int(when[6:-1]), when[-1])).astimezone(dt.timezone.utc)
    names, clock = when.split(" ")
    days = set(GROUPS["daily"] if names == "daily" else (DAYS.index(d) for d in names.split(",")))
    at = dt.time(*map(int, clock.split(":")))
    today = after.astimezone().date()
    for ahead in range(9):
        day = today + dt.timedelta(days=ahead)
        t = dt.datetime.combine(day, at).astimezone()  # naive is local time, so 09:00 stays 09:00 over a clock change
        if day.weekday() in days and t > after:
            return t.astimezone(dt.timezone.utc)
    raise ValueError(f"no time found for {when!r}")


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def local(iso: str) -> str:
    return dt.datetime.fromisoformat(iso).astimezone().strftime("%a %b %-d, %H:%M" if os.name != "nt" else "%a %b %d, %H:%M")


# ---------------------------------------------------------------- the table


class Schedules:
    """The jobs in harness.db. Safe to use from the server and from `kb-tool` at the same time."""

    FIELDS = ("name", "kind", "what", "when_spec", "enabled", "quiet", "workspace_id", "adapter", "model", "mode",
              "chat_id", "next_run", "last_run", "last_status", "failures")

    def __init__(self, store: SessionStore):
        self.store = store
        with store._lock, store._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS schedules (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, kind TEXT NOT NULL, what TEXT NOT NULL DEFAULT '',
                    when_spec TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1, quiet INTEGER NOT NULL DEFAULT 0,
                    workspace_id TEXT NOT NULL DEFAULT '', adapter TEXT NOT NULL DEFAULT '', model TEXT NOT NULL DEFAULT '',
                    mode TEXT NOT NULL DEFAULT 'edit', chat_id TEXT NOT NULL DEFAULT '', next_run TEXT NOT NULL,
                    last_run TEXT NOT NULL DEFAULT '', last_status TEXT NOT NULL DEFAULT '', failures INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL)""")

    def _rows(self, sql: str, args: tuple = ()) -> list[dict]:
        with self.store._lock, self.store._connect() as conn:
            return [dict(r) for r in conn.execute(sql, args).fetchall()]

    def list(self) -> list[dict]:
        return self._rows("SELECT * FROM schedules ORDER BY enabled DESC, next_run")

    def get(self, ref: str) -> dict | None:
        """By id or name."""
        return next(iter(self._rows("SELECT * FROM schedules WHERE id = ? OR name = ? COLLATE NOCASE", (ref, ref.strip()))), None)

    def add(self, name: str, kind: str, what: str, when: str, *, quiet: bool = False, workspace_id: str = "",
            adapter: str = "", model: str = "", mode: str = "edit") -> dict:
        """A new job, or the new version of the one with this name (its chat stays)."""
        name, what, spec = name.strip(), what.strip(), parse_when(when)
        if not name:
            raise ValueError("A schedule needs a name.")
        if kind not in ("command", "prompt", "health"):
            raise ValueError(f"Unknown kind of job: {kind}")
        if kind != "health" and not what:
            raise ValueError("A schedule needs a command or a prompt.")
        fields = {"name": name, "kind": kind, "what": what, "when_spec": spec, "enabled": 1, "quiet": int(quiet), "failures": 0,
                  "workspace_id": workspace_id, "adapter": adapter, "model": model, "mode": mode, "next_run": next_run(spec, _now()).isoformat()}
        old = self.get(name)
        if old:
            return self.update(old["id"], **fields)
        fields |= {"id": secrets.token_hex(4), "created_at": utcnow()}
        with self.store._lock, self.store._connect() as conn:
            conn.execute(f"INSERT INTO schedules ({', '.join(fields)}) VALUES ({', '.join('?' * len(fields))})", tuple(fields.values()))
        return self.get(fields["id"])

    def update(self, job_id: str, **fields: Any) -> dict:
        clean = {k: v for k, v in fields.items() if k in self.FIELDS}
        with self.store._lock, self.store._connect() as conn:
            conn.execute(f"UPDATE schedules SET {', '.join(f'{k} = ?' for k in clean)} WHERE id = ?", (*clean.values(), job_id))
        return self.get(job_id) or {}

    def remove(self, job_id: str) -> None:
        """The job goes; its chat stays."""
        with self.store._lock, self.store._connect() as conn:
            conn.execute("DELETE FROM schedules WHERE id = ?", (job_id,))

    def resume(self, job_id: str) -> dict:
        job = self.get(job_id)
        return self.update(job_id, enabled=1, failures=0, next_run=next_run(job["when_spec"], _now()).isoformat())

    def take_due(self, now: dt.datetime) -> list[dict]:
        """The jobs to run now, each already moved on to its next time, so none runs twice."""
        out = []
        for job in self._rows("SELECT * FROM schedules WHERE enabled = 1 AND next_run <= ? ORDER BY next_run", (now.isoformat(),)):
            out.append(self.update(job["id"], next_run=next_run(job["when_spec"], now).isoformat()))
        return [j for j in out if j]


# ---------------------------------------------------------------- running them


def _fence(text: str) -> str:
    text = text.strip()
    if len(text) > OUTPUT_CHARS:
        text = "(start left out)\n" + text[-OUTPUT_CHARS:]
    ticks = "`" * max(3, 1 + max((len(t) for t in re.findall(r"`+", text)), default=0))
    return f"{ticks}\n{text}\n{ticks}" if text else "(no output)"


def _problems(report: dict, before: dict | None) -> list[dict]:
    """Errors, and warnings the last check didn't have. A file's old warning with a new number in it is still old."""
    def key(f: dict) -> tuple:
        return f.get("severity"), f.get("category"), f.get("path")
    known = {key(f) for f in (before or {}).get("findings") or []}
    return [f for f in report.get("findings") or []
            if f.get("severity") == "error" or (f.get("severity") == "warning" and key(f) not in known)]


class Scheduler:
    """The server's side: runs what is due and writes the results into each job's chat."""

    def __init__(self, cfg, store: SessionStore, hub, halted) -> None:
        self.cfg, self.store, self.hub, self.halted = cfg, store, hub, halted
        self.table = Schedules(store)
        self.running: dict[str, asyncio.Task] = {}
        maint = cfg.data.setdefault("maintenance", {})
        if not maint.get("schedules_seeded"):  # once, so a removed default stays removed
            if not self.table.get(HEALTH_NAME):
                job = self.table.add(HEALTH_NAME, "health", "", "sun 09:00", quiet=True)
                if not maint.get("weekly_scan_enabled", True):  # the switch of the loop this replaced
                    self.table.update(job["id"], enabled=0)
            maint["schedules_seeded"] = True
            cfg.save()

    async def loop(self) -> None:
        try:
            for job in self.table.list():
                if job["last_status"] == "running":
                    self.table.update(job["id"], last_status="cut off")
                    if job["kind"] != "prompt":  # a cut-off turn says so itself
                        await self.post(job, f"**Cut off:** the harness stopped during this run. Next run: {local(job['next_run'])}.")
            while True:
                try:
                    if not self.halted():
                        self.tick()
                except Exception:
                    logger.exception("could not look for scheduled jobs")
                await asyncio.sleep(CHECK_S)
        finally:
            for task in self.running.values():
                task.cancel()
            await asyncio.gather(*self.running.values(), return_exceptions=True)

    def tick(self, now: dt.datetime | None = None) -> None:
        for job in self.table.take_due(now or _now()):
            if job["id"] in self.running:
                continue  # still busy with the last run: this time is skipped
            task = self.running[job["id"]] = asyncio.create_task(self._run(job))
            task.add_done_callback(lambda _t, i=job["id"]: self.running.pop(i, None))

    async def _run(self, job: dict) -> None:
        self.table.update(job["id"], last_run=utcnow(), last_status="running")
        try:
            ok = await {"command": self._command, "prompt": self._prompt, "health": self._health}[job["kind"]](job)
        except Exception as exc:
            logger.exception("scheduled job %s failed", job["name"])
            ok = False
            await self.post(job, f"**Didn't run:** {getattr(exc, 'detail', None) or exc}")
        now = self.table.get(job["id"])
        if not now:
            return  # removed while it ran
        failures = 0 if ok else now["failures"] + 1
        self.table.update(job["id"], last_status="ok" if ok else "failed", failures=failures)
        if failures >= MAX_FAILURES:
            self.table.update(job["id"], enabled=0)
            await self.post(job, f"**Paused:** this job failed {failures} times in a row. Once the cause is fixed, ask for it to be resumed.")

    def chat(self, job: dict) -> str:
        """The job's own chat; a new one if it has none yet or the user deleted it."""
        now = self.table.get(job["id"]) or job
        sess = self.store.get_session(now["chat_id"]) if now["chat_id"] else None
        if sess and not sess.get("archived"):
            return sess["id"]
        acfg = self.cfg.data.get("adapters") or {}
        adapter = job["adapter"] or acfg.get("default_adapter") or next(iter(acfg.get("enabled") or ()), "pi-durable")
        model = job["model"] if job["adapter"] else (acfg.get("default_model") or "")
        sess = self.store.create_session(f"Schedule: {job['name']}", self.workspace(job)["id"], adapter, model, job["mode"])
        self.table.update(job["id"], chat_id=sess["id"])
        return sess["id"]

    def workspace(self, job: dict) -> dict:
        if job["workspace_id"]:
            ws = self.cfg.get_workspace(job["workspace_id"])
            if not ws:
                raise ValueError("The workspace of this job is no longer set up.")
            return ws
        spaces = self.cfg.data.get("workspaces") or []
        return next((w for w in spaces if w.get("is_kb")), None) or spaces[0]

    async def post(self, job: dict, text: str) -> None:
        sid = self.chat(job)
        msg = self.store.add_message(sid, "assistant", text, meta={"schedule": job["id"]})
        await self.hub.broadcast(sid, {"type": "assistant_message", "message": msg})
        if should_auto_compact(self.store.list_messages(sid, limit=500)):
            soft_compact_session(self.store, sid)  # no turn does it here, and a chat only loads its first few hundred

    async def _command(self, job: dict) -> bool:
        ws, kb = self.workspace(job)["path"], self.cfg.kb_root
        blocked = check_shell_command(job["what"], ws, Path(kb))
        if blocked:
            raise ValueError(blocked)
        req = RunRequest(session_id="", prompt="", workspace_path=ws, kb_root=str(kb), mode="edit")
        started = time.monotonic()
        with PushGuardEnv(allow_push=False, req=req) as env:
            # A process group of its own, so that stopping it stops what it started too.
            proc = await asyncio.create_subprocess_shell(
                job["what"], cwd=ws, env=env, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT, start_new_session=sys.platform != "win32")
            try:
                out, _ = await asyncio.wait_for(proc.communicate(), COMMAND_TIMEOUT_S)
            except asyncio.TimeoutError:
                await self.post(job, f"**Stopped:** `{job['what']}` ran for more than {COMMAND_TIMEOUT_S // 60} minutes.")
                return False
            finally:
                if proc.returncode is None:
                    with contextlib.suppress(ProcessLookupError, PermissionError):
                        proc.kill() if sys.platform == "win32" else os.killpg(proc.pid, signal.SIGKILL)
                    await proc.wait()
        ok = proc.returncode == 0
        if not ok or not job["quiet"]:
            head = "Done" if ok else f"Failed (exit code {proc.returncode})"
            await self.post(job, f"**{head}** in {time.monotonic() - started:.0f} s: `{job['what']}`\n\n{_fence(out.decode(errors='replace'))}")
        return ok

    async def _prompt(self, job: dict) -> bool:
        sid = self.chat(job)
        if self.hub.is_running(sid) or self.hub.waits_for_user(sid):
            return True  # busy, or waiting for the user's answer: this time is skipped
        # A new agent session every run, or each would reread all the earlier ones. The harness still gives it a
        # short summary of the chat so far.
        self.store.update_session(sid, backend_session_id="")
        await self.hub.start_turn(sid, job["what"], message_meta={"schedule": job["id"]})
        task = self.hub.active_tasks.get(sid)
        if task:
            await asyncio.shield(task)
        if self.store.get_session(sid)["status"] == "paused_quota":
            return True  # out of allowance: the harness carries this turn on by itself once it is back
        last = (self.store.list_messages(sid, limit=100_000) or [{}])[-1]
        return last.get("role") == "assistant" and not last["meta"].get("error") and "**Error:**" not in last["content"]

    async def _health(self, job: dict) -> bool:
        before = self.store.latest_health_run()
        report = await asyncio.to_thread(run_kb_health, self.cfg.kb_root, True, True)
        self.store.save_health_run(report)  # what the Health tab shows
        self.cfg.data["maintenance"]["last_health_scan"] = report.get("checked_at")
        self.cfg.save()
        found = _problems(report, before)
        if found:
            lines = [f"- **{f['severity']}** ({f.get('category')}) {f.get('path') or ''}: {f.get('message')}" for f in found[:20]]
            more = f"\n- and {len(found) - 20} more, in the Health tab" if len(found) > 20 else ""
            await self.post(job, f"The health check found {len(found)} problem{'s' if len(found) != 1 else ''} (errors, and warnings that are new):\n\n" + "\n".join(lines) + more)
        return True


# ---------------------------------------------------------------- kb-tool schedule


def add_arguments(p, common) -> None:
    sub = p.add_subparsers(dest="scmd", required=True)
    sub.add_parser("list", parents=[common], help="Every job, when it runs next, and how the last run went.")
    a = sub.add_parser("add", parents=[common], help="Add a job, or change the one with this name. Agents: only what the user asked for.")
    a.add_argument("name")
    a.add_argument("--when", required=True, help=WHEN_HELP.replace("%", "%%"))
    what = a.add_mutually_exclusive_group(required=True)
    what.add_argument("--command", help="A shell command (no tokens). Prefer this when one will do.")
    what.add_argument("--prompt", help="A message to an agent. Spends model allowance on every run.")
    a.add_argument("--quiet", action="store_true", help="A command that worked says nothing; only failures show.")
    a.add_argument("--model", default="", help="For --prompt: ADAPTER:MODEL (default: this chat's).")
    a.add_argument("--mode", choices=["plan", "edit"], default="edit", help="For --prompt: plan only reads.")
    for name, text in (("pause", "Keep the job but don't run it."), ("resume", "Run a paused job again."),
                       ("remove", "Delete the job. Its chat stays."), ("run", "Run it now, as well as at its time.")):
        sub.add_parser(name, parents=[common], help=text).add_argument("job", help="Its name or id.")


def command(args, store: SessionStore) -> dict:
    table = Schedules(store)
    if args.scmd == "list":
        return {"ok": True, "schedules": table.list()}
    if args.scmd == "add":
        here = store.get_session(os.environ.get("KB_HARNESS_SESSION_ID", "")) or {}  # the chat that asks for it
        if here.get("mode") == "plan":
            return {"ok": False, "error": "This chat is in Plan mode, which changes nothing. Switch it to Edit to schedule a job."}
        adapter, _, model = args.model.partition(":") if args.model else (here.get("adapter", ""), "", here.get("model", ""))
        try:
            job = table.add(args.name, "command" if args.command else "prompt", args.command or args.prompt, args.when, quiet=args.quiet,
                            workspace_id=here.get("workspace_id", ""), adapter=adapter, model=model, mode=args.mode)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": True, "schedules": [job]}
    job = table.get(args.job)
    if not job:
        return {"ok": False, "error": f"No schedule called {args.job!r}. `kb-tool schedule list` shows them."}
    if args.scmd == "remove":
        table.remove(job["id"])
        return {"ok": True, "removed": job["name"]}
    if args.scmd == "pause":
        job = table.update(job["id"], enabled=0)
    elif args.scmd == "resume":
        job = table.resume(job["id"])
    else:
        if not job["enabled"]:
            return {"ok": False, "error": "It is paused. Resume it first."}
        job = table.update(job["id"], next_run=utcnow())
    return {"ok": True, "schedules": [job]}


def describe(res: dict) -> str:
    if "removed" in res:
        return f"Removed: {res['removed']}. Its chat stays."
    lines = []
    for j in res["schedules"]:
        state = f"next {local(j['next_run'])}" if j["enabled"] else "paused"
        last = f", last {local(j['last_run'])}: {j['last_status']}" if j["last_run"] else ""
        lines.append(f"- {j['name']} [{j['id']}]: {j['when_spec']}, {state}{last}\n  {j['kind']}{': ' + j['what'][:200] if j['what'] else ''}")
    return "\n".join(lines) or "No scheduled jobs."
