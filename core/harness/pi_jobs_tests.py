"""Durable jobs end to end: a job waits for the user, the turn ends, the answer (or a restart) carries it on.

The real server hub, adapter, Node runner and SQLite database; only the model is scripted (scripted_provider.mjs), and
the factory is a stand-in that takes exactly the real command line's arguments.
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys
import time
from pathlib import Path

import pytest
from fastapi import HTTPException

from core.harness import pi_jobs
from core.harness.server import JobAnswerRequest, create_app

HERE = Path(__file__).resolve().parent
FACTORY_EXT = HERE / "factory_durable_ext.mjs"
pytestmark = pytest.mark.skipif(
    not shutil.which("node") or not (HERE / "pi_durable" / "node_modules" / "@earendil-works" / "pi-durable").is_dir(),
    reason="Node / @earendil-works/pi-durable not installed")
needs_factory = pytest.mark.skipif(not FACTORY_EXT.is_file(), reason="the private factory extension isn't in this copy")

PARK = 'CALL kb_journal {"action": "park", "signal": "ship", "workflow": "release", "prompt": "Ship version 2?"}'

FAKE_FACTORY = r'''
import argparse, json, sys, time
from pathlib import Path
ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest="cmd", required=True)
def cmd(name, *args):
    p = sub.add_parser(name); p.add_argument("--repo"); p.add_argument("--run-id")
    for a in args: p.add_argument(a)
    return p
cmd("gate"); cmd("status"); cmd("plan", "brief", "--ask"); cmd("resume"); cmd("build", "planning_run")
d = cmd("decide", "slice"); d.add_argument("--commit", default="")
g = d.add_mutually_exclusive_group(required=True); g.add_argument("--approve", action="store_true"); g.add_argument("--send-back")
a = ap.parse_args()
runs = Path(a.repo) / ".factory" / "fake"; runs.mkdir(parents=True, exist_ok=True)
with (runs / "calls.txt").open("a") as fh: fh.write(" ".join([a.cmd, a.run_id or "", *(["approve"] if getattr(a, "approve", 0) else []), getattr(a, "send_back", None) or ""]).strip() + "\n")
f = runs / f"{a.run_id}.json"
def save(**kw):
    st = json.loads(f.read_text()) if f.exists() else {"run_id": a.run_id, "plan_title": "Widgets", "live": False, "waiting": [], "answered": [], "open_findings": []}
    f.write_text(json.dumps(st | kw)); return st | kw
if a.cmd == "status":
    if not f.exists(): sys.exit("no such run")
    print(f.read_text())
elif a.cmd == "plan":
    save(status="running", planning=True, live=True); time.sleep(0.5)
    save(status="parked", live=False, waiting=[{"slice": "plan", "commit": "c1", "reason": "Passed its checks"}])
elif a.cmd == "decide":
    st = json.loads(f.read_text())
    if a.commit and a.commit != st["waiting"][0]["commit"]: sys.exit("it isn't what was shown")
    save(waiting=[], answered=[a.slice], last="approve" if a.approve else a.send_back)
elif a.cmd == "resume":
    st = save(status="running", live=True, answered=[]); time.sleep(0.5)
    if st.get("last") == "approve": save(status="completed", live=False)
    if st.get("last") == "approve":  # as the real one: approving a plan starts its build, which takes a moment to show
        (Path(a.repo) / ".factory" / "logs" / f"{a.run_id}-build.log").touch()
    else: save(status="parked", live=False, waiting=[{"slice": "plan", "commit": "c2", "reason": "Second try"}])
elif a.cmd == "gate": print('{"passed": true}')
elif a.cmd == "build":
    save(status="running", planning=False, live=True)
    while not (runs / "go").exists(): time.sleep(0.1)
    save(status="completed", live=False)
'''


class Chat:
    """One harness on its own config folder, and one pi-durable chat in it."""

    def __init__(self, tmp: Path) -> None:
        self.tmp, self.ws = tmp, tmp / "project"
        self.start()
        self.sid = self.store.create_session("Main", "w", "pi-durable", "gemini-app/scripted", "edit")["id"]

    def start(self) -> None:
        app = create_app(config_dir=self.tmp / "cfg")
        data = app.state.cfg.data
        data["workspaces"] = [*(w for w in data.get("workspaces", []) if w["id"] != "w"), {"id": "w", "name": "W", "path": str(self.ws), "is_kb": False}]
        self.app, self.hub, self.store = app, app.state.hub, app.state.store

    @property
    def status(self) -> str:
        return self.store.get_session(self.sid)["status"]

    def last(self) -> str:
        return [m for m in self.store.list_messages(self.sid) if m["role"] == "assistant"][-1]["content"]

    async def until(self, check, seconds: float = 30):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if got := check():
                return got
            await asyncio.sleep(0.05)
        raise AssertionError(f"timed out; status {self.status}, jobs {self.hub.jobs(self.sid)}, last: {self.store.list_messages(self.sid)[-1]}")

    async def done(self) -> str:
        await self.until(lambda: not self.hub.is_running(self.sid))
        return self.last()

    async def say(self, text: str, **kw) -> str:
        await self.hub.start_turn(self.sid, text, **kw)
        return await self.done()

    def ask(self) -> dict:
        (job,) = [j for j in self.hub.jobs(self.sid) if j["ask"]]
        return job

    async def answer(self, **kw) -> str:
        job = self.ask()
        await self.hub.answer_job(self.sid, job["id"], JobAnswerRequest(**({"key": job["ask"]["key"]} | kw)))
        return await self.done()


@pytest.fixture
def chat(tmp_path: Path, monkeypatch) -> Chat:
    tmp = tmp_path.resolve()
    provider = tmp / "pi" / "npm" / "node_modules" / "pi-gemini-app" / "extensions" / "pi"
    provider.mkdir(parents=True)
    (provider / "provider.js").write_text(f'export {{ createGeminiAppProvider }} from "{(HERE / "pi_durable" / "scripted_provider.mjs").as_uri()}";\n')
    (tmp / "project" / ".git").mkdir(parents=True)
    fake = tmp / "factory"
    fake.write_text(f"#!{sys.executable}\n{FAKE_FACTORY}")
    fake.chmod(0o755)
    (tmp / "factory_repo").mkdir()
    for name, value in {"PI_CODING_AGENT_DIR": tmp / "pi", "KB_HARNESS_CONFIG_DIR": tmp / "cfg", "FACTORY_BIN": fake,
                        "FACTORY_REPO_PATH": tmp / "factory_repo", "KB_FACTORY_POLL_MS": "200"}.items():
        monkeypatch.setenv(name, str(value))
    return Chat(tmp)


def test_a_waiting_job_ends_the_turn_and_the_answer_carries_it_on(chat: Chat) -> None:
    async def go() -> None:
        assert "**Waiting for your answer:** release: ship" in await chat.say(PARK)
        assert chat.status == "waiting_approval" and not chat.hub.is_running(chat.sid)
        job = chat.ask()
        assert (job["kind"], job["ask"]["detail"]) == ("kb.workflow", "Ship version 2?")
        said = await chat.answer(approved=True, note="after lunch")
        assert '"approved": true' in said and "after lunch" in said
        assert chat.status == "idle" and chat.hub.jobs(chat.sid) == []
        users = [m["content"] for m in chat.store.list_messages(chat.sid) if m["role"] == "user"]
        assert users[-1] == "Approved: release: ship\n\nafter lunch"
        assert await chat.say("still there?") == "SAID still there?"
    asyncio.run(go())


def test_it_waits_through_a_restart_and_can_be_declined(chat: Chat) -> None:
    async def first() -> None:
        await chat.say(PARK)
        await chat.hub.shutdown_all()

    async def second() -> None:
        await chat.hub.resume_left_jobs()
        assert chat.status == "waiting_approval" and not chat.hub.is_running(chat.sid), "only the user can go on"
        assert '"approved": false' in await chat.answer(approved=False)
    asyncio.run(first())
    chat.start()
    asyncio.run(second())


def test_only_the_question_on_screen_is_answered_and_only_once(chat: Chat) -> None:
    async def go() -> None:
        await chat.say(PARK)
        with pytest.raises(HTTPException) as err:
            await chat.answer(key="another", approved=True)
        assert err.value.status_code == 409 and chat.status == "waiting_approval"
        job = chat.ask()
        await chat.answer(approved=True)
        with pytest.raises(HTTPException) as err:
            await chat.hub.answer_job(chat.sid, job["id"], JobAnswerRequest(key=job["ask"]["key"], approved=True))
        assert err.value.status_code == 409
    asyncio.run(go())


def test_messages_wait_behind_the_question_or_end_it(chat: Chat) -> None:
    async def go() -> None:
        await chat.say(PARK)
        with pytest.raises(HTTPException) as err:
            await chat.hub.start_turn(chat.sid, "hello")
        assert err.value.status_code == 423
        assert await chat.hub.deliver(chat.sid, "and then this") == "queued"
        await chat.answer(approved=True)
        await chat.until(lambda: chat.last() == "SAID and then this")
        await chat.done()
        await chat.say(PARK)
        assert await chat.say("never mind", force=True) == "SAID never mind"
        assert chat.status == "idle" and chat.hub.jobs(chat.sid) == []
    asyncio.run(go())


def test_a_job_can_be_stopped_and_the_agent_is_told(chat: Chat) -> None:
    async def go() -> None:
        await chat.say(PARK)
        assert "The user stopped this job" in await chat.answer(cancel=True)
        assert chat.status == "idle"
    asyncio.run(go())


def _calls(chat: Chat) -> list[str]:
    lines = (chat.ws / ".factory" / "fake" / "calls.txt").read_text().splitlines()
    return [c for c in lines if not c.startswith("status")]


@needs_factory
def test_a_plan_is_shown_sent_back_and_approved(chat: Chat) -> None:
    async def go() -> None:
        await chat.say(f'CALL factory_plan {{"repo": "{chat.ws}", "brief": "docs/b.md", "ask": "part 1", "run_id": "p1"}}')
        ask = chat.ask()["ask"]
        assert ask["title"] == "Approve the plan and start building: Widgets" and "Passed its checks" in ask["detail"]
        with pytest.raises(HTTPException) as err:
            await chat.answer(approved=False)
        assert err.value.status_code == 400, "sending back needs a note"
        await chat.answer(approved=False, note="--smaller parts")
        assert "Second try" in chat.ask()["ask"]["detail"], "a second question, under a key of its own"
        said = await chat.answer(approved=True)
        assert '"buildRun": "p1-build"' in said and '"ok": true' in said
        assert _calls(chat) == ["plan p1", "decide p1 --smaller parts", "resume p1", "decide p1 approve", "resume p1"]
    asyncio.run(go())


@needs_factory
def test_a_build_the_approval_has_just_started_is_not_started_again(chat: Chat) -> None:
    async def go() -> None:
        await chat.say(f'CALL factory_plan {{"repo": "{chat.ws}", "brief": "docs/b.md", "run_id": "p1"}}')
        await chat.answer(approved=True)
        await chat.hub.start_turn(chat.sid, f'CALL factory_build {{"repo": "{chat.ws}", "run_id": "p1"}}')
        await chat.until(lambda: chat.hub.jobs(chat.sid))
        await asyncio.sleep(1.5)
        assert "build p1-build" not in _calls(chat)
        done = {"run_id": "p1-build", "status": "completed", "planning": False, "live": False, "waiting": [], "answered": []}
        (chat.ws / ".factory" / "fake" / "p1-build.json").write_text(json.dumps(done))
        assert '"ok": true' in await chat.done() and "build p1-build" not in _calls(chat)
    asyncio.run(go())


@needs_factory
def test_work_that_changed_since_it_was_shown_is_shown_again(chat: Chat) -> None:
    async def go() -> None:
        await chat.say(f'CALL factory_plan {{"repo": "{chat.ws}", "brief": "docs/b.md", "run_id": "p1"}}')
        state = chat.ws / ".factory" / "fake" / "p1.json"
        state.write_text(state.read_text().replace('"c1"', '"c9"'))
        await chat.answer(approved=True)
        assert chat.ask()["ask"]["commit"] == "c9" and "resume p1" not in _calls(chat)
    asyncio.run(go())


@needs_factory
def test_a_build_goes_on_through_a_restart(chat: Chat) -> None:
    runs = chat.ws / ".factory" / "fake"
    runs.mkdir(parents=True)
    (runs / "p1.json").write_text(json.dumps({"run_id": "p1", "status": "completed", "planning": True, "live": False, "waiting": []}))

    async def first() -> None:
        await chat.hub.start_turn(chat.sid, f'CALL factory_build {{"repo": "{chat.ws}", "run_id": "p1"}}')
        await chat.until(lambda: (runs / "p1-build.json").exists())
        await chat.until(lambda: pi_jobs.can_be_left(chat.hub.jobs(chat.sid)))
        await chat.hub.shutdown_all()
        assert "goes on by itself" in chat.last()

    async def second() -> None:
        assert chat.hub.jobs(chat.sid)[0]["kind"] == "factory.build"
        await chat.hub.resume_left_jobs()
        assert chat.hub.is_running(chat.sid)
        (runs / "go").touch()
        said = await chat.done()
        assert '"runId": "p1-build"' in said and '"ok": true' in said
        assert _calls(chat) == ["build p1-build"], "started once"
    asyncio.run(first())
    chat.start()
    asyncio.run(second())


@needs_factory
def test_stopping_the_turn_ends_the_job_but_not_the_run(chat: Chat) -> None:
    async def go() -> None:
        runs = chat.ws / ".factory" / "fake"
        runs.mkdir(parents=True)
        (runs / "p1.json").write_text(json.dumps({"run_id": "p1", "status": "completed", "planning": True, "live": False, "waiting": []}))
        await chat.hub.start_turn(chat.sid, f'CALL factory_build {{"repo": "{chat.ws}", "run_id": "p1"}}')
        await chat.until(lambda: (runs / "p1-build.json").exists())
        await chat.hub.cancel_turn(chat.sid)
        await chat.done()
        assert chat.hub.jobs(chat.sid) == [] and chat.status == "idle"
        (runs / "go").touch()
        await chat.until(lambda: json.loads((runs / "p1-build.json").read_text())["status"] == "completed")
    asyncio.run(go())


def test_a_delegate_cut_off_by_a_restart_is_not_run_twice(chat: Chat, monkeypatch) -> None:
    ran = chat.tmp / "ran"
    cli = chat.tmp / "cli.py"
    cli.write_text(f"import time\nopen({str(ran)!r}, 'a').write('x')\ntime.sleep(60)\n")
    monkeypatch.setattr("core.harness.adapters.pi_durable.KB_CLI_SCRIPT", str(cli))

    async def first() -> None:
        await chat.hub.start_turn(chat.sid, 'CALL kb_delegate {"prompt": "count", "combo": "cheap"}')
        await chat.until(ran.exists)
        await chat.hub.shutdown_all()

    async def second() -> None:
        await chat.hub.resume_left_jobs()
        assert "cut this off part-way" in await chat.done()
        assert ran.read_text() == "x"
    asyncio.run(first())
    chat.start()
    asyncio.run(second())


def test_every_job_tool_starts_from_a_chat(chat: Chat) -> None:
    cli = chat.tmp / "core" / "harness" / "kb_cli.py"  # an empty knowledgebase: the gate's scripts count as skipped
    cli.parent.mkdir(parents=True)
    cli.write_text("import json, sys\nprint(json.dumps({'ok': True, 'ran': sys.argv[3:]}))\n")
    chat.app.state.cfg.kb_root = chat.tmp

    async def go() -> None:
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr("core.harness.adapters.pi_durable.KB_CLI_SCRIPT", str(cli))
            assert '"integrity"' in (said := await chat.say("CALL kb_gate {}")) and '"failedStage": null' in said
            assert "colab" in await chat.say('CALL kb_colab {"action": "status"}')
            assert "delegate" in await chat.say('CALL kb_delegate {"prompt": "x"}')
            if FACTORY_EXT.is_file():
                assert '"passed": true' in await chat.say(f'CALL factory_gate {{"repo": "{chat.ws}"}}')
    asyncio.run(go())


def test_a_delegated_agent_cannot_wait_for_the_user(chat: Chat) -> None:
    from core.harness.adapters.base import RunRequest
    from core.harness.adapters.pi_durable import PiDurableAdapter, session_db

    async def go() -> list:
        req = RunRequest(session_id="subagent-1", prompt=PARK, workspace_path=str(chat.ws), kb_root=str(HERE.parents[1]), model="gemini-app/scripted")
        return [ev async for ev in PiDurableAdapter().stream(req, asyncio.Event())]
    events = asyncio.run(go())
    assert any(ev.type == "error" and "needs the user's answer" in ev.text for ev in events)
    assert pi_jobs.live_jobs(session_db(chat.tmp / "cfg", "subagent-1")) == [], "nothing is left waiting"


def test_the_agent_is_told_to_use_its_own_tools() -> None:
    from core.harness.adapters.base import NATIVE_TOOL_PROMPT, RunRequest, build_effective_prompt

    req = RunRequest(session_id="s", prompt="hi", workspace_path=str(HERE), kb_root=str(HERE))
    native, plain = build_effective_prompt(req, native_tools=NATIVE_TOOL_PROMPT), build_effective_prompt(req)
    assert "`kb_delegate` tool" in native and "kb-tool delegate" not in native and "kb-tool gate" not in native
    assert "kb-tool delegate --combo cheap" in plain and "kb-tool gate" in plain


def test_the_agent_can_schedule_a_job(chat: Chat) -> None:
    from core.harness.scheduled_tasks import Schedules

    asyncio.run(chat.say('CALL kb_schedule {"action": "add", "name": "Drafts", "when": "sun 9am", "prompt": "--- look at the drafts", "mode": "plan"}'))
    job = Schedules(chat.store).get("drafts")
    assert (job["kind"], job["what"], job["when_spec"], job["mode"]) == ("prompt", "--- look at the drafts", "sun 09:00", "plan")
    here = chat.store.get_session(chat.sid)  # it runs with the agent, model and workspace of the chat that asked
    assert (job["adapter"], job["model"], job["workspace_id"]) == (here["adapter"], here["model"], here["workspace_id"])
