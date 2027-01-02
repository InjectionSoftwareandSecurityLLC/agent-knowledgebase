"""Scheduled jobs: reading times, the table, and real runs inside the real server (only the agent is a stand-in)."""
from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from core.harness import scheduled_tasks as st
from core.harness.adapters.base import BaseAdapter, StreamEvent
from core.harness.config import HarnessConfig
from core.harness.server import create_app
from core.harness.store import SessionStore

KB = Path(__file__).resolve().parents[2]
posix = pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell")


@pytest.fixture
def new_york(monkeypatch):
    if not hasattr(time, "tzset"):
        pytest.skip("no tzset")
    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


@pytest.mark.parametrize("raw, want", [
    ("sun 09:00", "sun 09:00"), ("Every Sunday at 9am", "sun 09:00"), ("mon, thu 18:30", "mon,thu 18:30"),
    ("daily 8", "daily 08:00"), ("every day at 12am", "daily 00:00"), ("weekdays 12:15pm", "mon,tue,wed,thu,fri 12:15"),
    ("every 6h", "every 6h"), ("every 30 minutes", "every 30m"), ("every 2 days", "every 2d")])
def test_times_are_read(raw, want):
    assert st.parse_when(raw) == want == st.parse_when(want)


@pytest.mark.parametrize("raw", ["", "sometimes", "sun", "sun 25:00", "sun 13pm", "sunk 09:00", "every 1m", "every 0h", "09:00", "blursday 9"])
def test_unreadable_times_are_refused(raw):
    with pytest.raises(ValueError):
        st.parse_when(raw)


def test_next_run_is_local_time_over_a_clock_change(new_york):
    sat = dt.datetime(2027, 3, 13, 12, tzinfo=dt.timezone.utc)  # clocks go forward on Sunday the 14th
    assert st.next_run("daily 09:00", sat).isoformat() == "2027-03-13T14:00:00+00:00"
    assert st.next_run("sun 09:00", sat).isoformat() == "2027-03-14T13:00:00+00:00"
    at_nine = dt.datetime(2027, 3, 14, 13, tzinfo=dt.timezone.utc)
    assert st.next_run("sun 09:00", at_nine).isoformat() == "2027-03-21T13:00:00+00:00"  # never the same moment again
    assert st.next_run("every 6h", sat) == sat + dt.timedelta(hours=6)


def test_a_missed_job_is_due_once(tmp_path):
    table = st.Schedules(SessionStore(tmp_path / "harness.db"))
    job = table.add("Backup", "command", "true", "every 1h")
    week_later = st._now() + dt.timedelta(days=7)
    assert [j["id"] for j in table.take_due(week_later)] == [job["id"]]
    assert table.take_due(week_later) == []
    assert table.add("backup", "command", "false", "daily 9")["id"] == job["id"]  # the same name changes the job
    table.update(job["id"], enabled=0)
    assert table.take_due(week_later + dt.timedelta(days=7)) == []


class FakeAgent(BaseAdapter):
    """Answers every prompt, and records what it was given."""

    id = "fake"

    def __init__(self):
        self.seen = []

    def detect(self, override_path=None):
        return {"id": "fake", "available": True, "binary": "fake", "version": "1", "models": [{"id": "m", "label": "M"}]}

    async def stream(self, req, cancel_ev):
        self.seen.append(req)
        yield StreamEvent(type="session_id", text=f"backend-{len(self.seen)}")
        yield StreamEvent(type="delta", text="Nothing new.")


class Harness:
    def __init__(self, tmp: Path):
        self.ws = tmp / "project"
        self.ws.mkdir(exist_ok=True)
        self.app = create_app(config_dir=tmp / "cfg")
        self.cfg, self.store, self.sched = self.app.state.cfg, self.app.state.store, self.app.state.schedules
        self.cfg.data["workspaces"] = [{"id": "w", "name": "W", "path": str(self.ws), "is_kb": False}]
        self.table = self.sched.table

    async def run(self, job: dict) -> dict:
        self.table.update(job["id"], next_run=st.utcnow())
        self.sched.tick()
        await asyncio.wait_for(self.sched.running[job["id"]], 30)
        return self.table.get(job["id"])

    def said(self, job: dict) -> list[str]:
        chat = self.table.get(job["id"])["chat_id"]
        return [m["content"] for m in self.store.list_messages(chat)] if chat else []


@posix
def test_the_started_server_runs_a_due_job(tmp_path, monkeypatch):
    """The whole way: kb-tool adds it, the server's own loop finds it, its chat gets the result."""
    monkeypatch.setattr(st, "CHECK_S", 0.05)
    h = Harness(tmp_path)

    async def go():
        async with h.app.router.lifespan_context(h.app):
            env = {**os.environ, "KB_HARNESS_CONFIG_DIR": str(h.cfg.config_dir)}
            env.pop("KB_HARNESS_SESSION_ID", None)
            for args in (["add", "Say hi", "--when", "daily 9", "--command", "echo hi from $PWD"], ["run", "say hi"]):
                r = await asyncio.to_thread(subprocess.run, [sys.executable, "-I", str(KB / "core/harness/kb_cli.py"), "schedule", *args, "--json"],
                                            env=env, capture_output=True, text=True)
                assert r.returncode == 0, r.stderr
            job = json.loads(r.stdout)["schedules"][0]
            for _ in range(200):
                if h.table.get(job["id"])["last_status"] == "ok":
                    return h.said(job)
                await asyncio.sleep(0.05)
            raise AssertionError(h.table.get(job["id"]))

    said = asyncio.run(go())
    assert len(said) == 1 and f"hi from {h.ws}" in said[0] and "**Done**" in said[0]


@posix
def test_commands_fail_loudly_work_quietly_and_cannot_push(tmp_path):
    h = Harness(tmp_path)

    async def go():
        quiet = await h.run(h.table.add("Quiet", "command", "echo ok", "daily 9", quiet=True))
        assert quiet["last_status"] == "ok" and h.said(quiet) == []
        push = await h.run(h.table.add("Push", "command", "git push", "daily 9", quiet=True))
        assert push["last_status"] == "failed" and "git push is disabled" in h.said(push)[0]
        guarded = await h.run(h.table.add("Guarded", "command", f"rg x {KB}/wiki", "daily 9"))  # the agents' tool guard
        assert guarded["last_status"] == "failed" and "**Didn't run:**" in h.said(guarded)[0]

    asyncio.run(go())


@posix
def test_a_job_that_keeps_failing_is_paused(tmp_path):
    h = Harness(tmp_path)

    async def go():
        job = h.table.add("Broken", "command", "exit 3", "daily 9")
        for _ in range(st.MAX_FAILURES):
            job = await h.run(job)
        assert not job["enabled"] and "**Paused:**" in h.said(job)[-1]
        job = h.table.resume(job["id"])
        assert job["enabled"] and job["failures"] == 0

    asyncio.run(go())


@posix
def test_stopping_the_harness_stops_the_command_and_the_next_start_says_so(tmp_path, monkeypatch):
    monkeypatch.setattr(st, "CHECK_S", 0.05)
    h = Harness(tmp_path)
    job = h.table.add("Long", "command", "sleep 300 & echo $! > child; echo $$ > parent; wait", "daily 9")
    h.table.update(job["id"], next_run=st.utcnow())

    async def start(app, until):
        async with app.router.lifespan_context(app):
            for _ in range(200):
                if until():
                    return
                await asyncio.sleep(0.05)
            raise AssertionError("timed out")

    parent, child = h.ws / "parent", h.ws / "child"
    asyncio.run(start(h.app, lambda: parent.exists() and parent.read_text().strip()))
    time.sleep(0.3)
    for f in (parent, child):
        with pytest.raises(ProcessLookupError):
            os.kill(int(f.read_text()), 0)
    again = Harness(tmp_path)
    asyncio.run(start(again.app, lambda: again.said(job)))
    assert "**Cut off:**" in again.said(job)[0] and again.table.get(job["id"])["last_status"] == "cut off"


def test_a_prompt_runs_an_agent_afresh_and_never_approves_a_push(tmp_path):
    h = Harness(tmp_path)
    agent = FakeAgent()
    h.app.state.registry._adapters["fake"] = agent

    async def go():
        job = h.table.add("Drafts", "prompt", "Look for old drafts, then push it.", "weekdays 9", workspace_id="w", adapter="fake", model="m")
        for _ in range(2):
            job = await h.run(job)
            assert job["last_status"] == "ok", h.said(job)
        return job

    job = asyncio.run(go())
    assert h.said(job)[-1] == "Nothing new." and len(h.said(job)) == 4  # both runs in the one chat
    assert [r.allow_push for r in agent.seen] == [False, False]
    assert [r.backend_session_id for r in agent.seen] == ["", ""]


def test_a_deleted_chat_is_replaced(tmp_path):
    h = Harness(tmp_path)
    job = h.table.add("Job", "command", "true", "daily 9")
    first = h.sched.chat(job)
    assert h.sched.chat(job) == first
    h.store.delete_session(first)
    assert h.sched.chat(job) != first


def test_the_health_check_reports_errors_and_what_is_new(tmp_path, monkeypatch):
    h = Harness(tmp_path)
    old = {"severity": "warning", "category": "token_budget", "path": "core/tasks.md", "message": "47 done items"}
    report = {"findings": [{**old, "message": "48 done items"}]}
    monkeypatch.setattr(st, "run_kb_health", lambda *a: json.loads(json.dumps(report)))
    h.store.save_health_run({"findings": [old]})
    job = h.table.get(st.HEALTH_NAME)
    assert job["when_spec"] == "sun 09:00" and job["enabled"]

    async def go():
        await h.run(job)
        assert h.said(job) == []
        report["findings"].append({"severity": "error", "category": "links", "path": "a.md", "message": "broken link"})
        await h.run(job)
        assert len(h.said(job)) == 1 and "1 problem" in h.said(job)[0] and "broken link" in h.said(job)[0]

    asyncio.run(go())
    assert h.store.latest_health_run() == report


def test_the_default_job_stays_removed_and_keeps_the_old_switch(tmp_path):
    h = Harness(tmp_path)
    h.table.remove(h.table.get(st.HEALTH_NAME)["id"])
    assert Harness(tmp_path).table.get(st.HEALTH_NAME) is None
    cfg = HarnessConfig(config_dir=tmp_path / "off")
    cfg.data.setdefault("maintenance", {})["weekly_scan_enabled"] = False
    cfg.save()
    assert create_app(config_dir=tmp_path / "off").state.schedules.table.get(st.HEALTH_NAME)["enabled"] == 0


def test_a_plan_chat_cannot_schedule(tmp_path, monkeypatch):
    store = SessionStore(tmp_path / "harness.db")
    monkeypatch.setenv("KB_HARNESS_SESSION_ID", store.create_session("Plan", "w", "claude", mode="plan")["id"])
    p = argparse.ArgumentParser()
    st.add_arguments(p, argparse.ArgumentParser(add_help=False))
    res = st.command(p.parse_args(["add", "X", "--when", "daily 9", "--command", "true"]), store)
    assert not res["ok"] and "Plan mode" in res["error"]


def test_a_restart_asked_for_in_a_turn_happens_and_the_queue_goes_on(tmp_path):
    """The turn's end used to call a name that wasn't there, and dropped the queued messages with it."""
    h = Harness(tmp_path)
    agent = FakeAgent()
    h.app.state.registry._adapters["fake"] = agent
    hub, asked = h.app.state.hub, []
    assert hub.restart.__name__ == "_schedule_restart"
    hub.restart = lambda: asked.append(True)
    sid = h.store.create_session("Chat", "w", "fake", "m")["id"]

    async def go():
        (h.cfg.config_dir / "restart_after_turn").write_text("now")
        await hub.start_turn(sid, "first")
        await hub.enqueue_prompt(sid, "second")
        for _ in range(200):
            if len(agent.seen) == 2 and not hub.is_running(sid):
                return
            await asyncio.sleep(0.05)
        raise AssertionError("the queued message never ran")

    asyncio.run(go())
    assert asked == [True] and not (h.cfg.config_dir / "restart_after_turn").exists()
