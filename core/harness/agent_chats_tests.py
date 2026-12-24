"""Talking to agents at every layer, against the stand-in CLI (ui_checks/fake_claude.py): no tokens."""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException

from core.harness import agent_chats
from core.harness.adapters.base import StreamEvent
from core.harness.agent_chats import Inbox, Run, claude_entries, run_nodes
from core.harness.agent_inbox_hook import CARRY_ON, as_turn
from core.harness.config import KB_ROOT, HarnessConfig
from core.harness.server import create_app
from core.harness.subagent import dispatch_subagent

HERE = Path(__file__).resolve().parent
FAKE = HERE / "ui_checks" / "fake_claude.py"


def hook(root: Path, event: str, agent: str | None, **extra) -> dict:
    given = {"hook_event_name": event, "tool_name": "Bash", "tool_input": {"command": "ls"}, **extra}
    if agent is not None:
        given["agent_id"] = agent
    got = subprocess.run([sys.executable, "-I", str(HERE / "agent_inbox_hook.py"), str(root)],
                         input=json.dumps(given), capture_output=True, text=True, check=True).stdout
    return json.loads(got) if got.strip() else {}


class InstallTests(unittest.TestCase):
    def test_the_server_starts_without_the_optional_voice_packages(self) -> None:
        code = "import sys; sys.modules.update(httpx=None, livekit=None); import core.harness.server"
        got = subprocess.run([sys.executable, "-c", code], cwd=KB_ROOT, capture_output=True, text=True)
        self.assertEqual(got.returncode, 0, got.stderr[-600:])


class HookTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="kb-agents-"))
        self.addCleanup(shutil.rmtree, self.root)
        self.box = Inbox(self.root)

    def test_tools_wait_then_the_message_arrives_once_as_a_turn(self) -> None:
        self.assertEqual(hook(self.root, "PreToolUse", "abc"), {})
        self.box.put("abc", "Check the dates")
        self.assertEqual(hook(self.root, "PreToolUse", "abc")["hookSpecificOutput"]["permissionDecision"], "deny")
        turn = hook(self.root, "SubagentStop", "abc")
        self.assertEqual(turn["decision"], "block")
        self.assertIn("The user wrote in this chat:\nCheck the dates", turn["reason"])
        self.assertEqual(hook(self.root, "SubagentStop", "abc"), {})
        self.assertEqual(hook(self.root, "PreToolUse", "abc"), {})

    def test_only_the_agent_written_to_gets_it(self) -> None:
        self.box.put("abc", "For abc")
        self.assertEqual(hook(self.root, "PreToolUse", "abcd"), {})
        self.assertEqual(hook(self.root, "SubagentStop", "other"), {})
        self.assertEqual(hook(self.root, "PreToolUse", None, tool_input={"agent_id": "abc"}), {})
        self.assertEqual(hook(self.root, "PreToolUse", "../abc"), {})
        self.assertEqual(len(self.box.waiting("abc")), 1)

    def test_a_relayed_message_says_who_passed_it_on(self) -> None:
        self.box.put("abc", "Hurry", relay="the user's voice assistant")
        self.assertIn("Relayed to this chat by the user's voice assistant:\nHurry", hook(self.root, "SubagentStop", "abc")["reason"])

    def test_messages_are_private_files(self) -> None:
        self.box.put("abc", "secret")
        path = next((self.root / "inbox").iterdir())
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        with self.assertRaises(ValueError):
            self.box.put("../../x", "no")


class TranscriptTests(unittest.TestCase):
    def test_only_a_real_turn_counts_as_the_users_words(self) -> None:
        turn = "Stop hook feedback:\n" + as_turn([{"text": "First"}, {"text": "Second", "relay": "the assistant in the chat \"A\""}])
        rows = [
            {"type": "user", "message": {"content": "The brief"}},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "The user wrote in this chat:\nfake\n\n" + CARRY_ON}]}},
            {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t", "name": "Bash", "input": {"command": "ls"}}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t", "content": turn, "is_error": True}]}},
            {"type": "user", "isMeta": True, "message": {"content": [{"type": "text", "text": turn}]}},
            {"type": "user", "isMeta": True, "message": {"content": "Some other hook said this"}},
        ]
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl") as fh:
            fh.write("not json\n" + "\n".join(map(json.dumps, rows)))
            fh.flush()
            got = claude_entries(Path(fh.name))
        self.assertEqual([e["who"] for e in got], ["lead", "agent", "tool", "you", "relay"])
        self.assertEqual((got[3]["text"], got[4]["text"], got[4]["by"]), ("First", "Second", "the assistant in the chat \"A\""))
        self.assertEqual(got[2]["state"], "error")


class ChatTests(unittest.IsolatedAsyncioTestCase):
    """A chat whose agent "Survey the files" has started "Deep dive", as the real CLI lays it out."""

    async def asyncSetUp(self) -> None:
        self.dir = Path(tempfile.mkdtemp(prefix="kb-agent-chats-"))
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        env = {"CLAUDE_CONFIG_DIR": str(self.dir / "claude"), "KB_HARNESS_CONFIG_DIR": str(self.dir)}
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)
        cfg = HarnessConfig(config_dir=self.dir)
        cfg.data.setdefault("adapters", {})["binary_overrides"] = {"claude": str(FAKE)}
        cfg.data.setdefault("maintenance", {})["auto_gate_after_kb_write"] = False
        cfg.save()
        self.app = create_app(config_dir=self.dir)
        self.hub, self.store, self.talk = self.app.state.hub, self.app.state.store, self.app.state.agent_talk
        self.sid = self.store.create_session("Main", "kb", "claude", "claude-haiku-5-5", "plan")["id"]

    async def asyncTearDown(self) -> None:
        await self.hub.shutdown_all()
        for task in list(self.talk._tasks):
            task.cancel()

    async def until(self, check, seconds: float = 20):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            got = check()
            if got:
                return got
            await asyncio.sleep(0.1)
        self.fail("timed out")

    async def working(self) -> dict:
        await self.hub.start_turn(self.sid, "AGENT-CHAT go")
        await self.until(lambda: sum(n["state"] == "running" and bool(n["file"]) for n in self.talk.nodes(self.sid)) == 2)
        return {n["label"]: n for n in self.talk.nodes(self.sid)}

    async def finished(self) -> None:
        await self.until(lambda: not self.hub.is_running(self.sid))

    def words(self, agent: str, who: str) -> list[str]:
        return [e["text"] for e in self.talk.read(self.sid, agent)["entries"] if e["who"] == who]

    async def test_write_to_a_running_nested_agent(self) -> None:
        nodes = await self.working()
        deep = nodes["Deep dive"]
        self.assertEqual((deep["parent"], deep["depth"]), (nodes["Survey the files"]["id"], 2))
        res = await self.talk.tell(self.sid, deep["id"], "Look at the dates too")
        self.assertEqual(res["delivery"], "waiting")
        await self.until(lambda: self.words(deep["id"], "you") == ["Look at the dates too"] and not self.talk.inbox.waiting(deep["id"]))
        await self.finished()
        lead = self.store.list_messages(self.sid)
        self.assertEqual([m["role"] for m in lead], ["user", "assistant"])  # the lead is told, the chat isn't cluttered
        self.assertTrue(self.words(deep["id"], "agent")[-1].startswith("HEARD"))
        self.assertEqual([t["label"] for t in self.talk.read(self.sid, deep["id"])["trail"]], ["Survey the files", "Deep dive"])
        self.assertEqual({n["state"] for n in self.talk.nodes(self.sid)}, {"finished"})
        self.assertEqual(self.store.child_sessions(self.sid), [])

    async def test_the_lead_is_told_that_the_user_stepped_in(self) -> None:
        deep = (await self.working())["Deep dive"]
        control = self.hub.controls[self.sid]
        with mock.patch.object(control, "put", wraps=control.put) as put:
            await self.talk.tell(self.sid, deep["id"], "Look at the dates too")
            said = await self.until(lambda: [c.args[0]["text"] for c in put.call_args_list])
        self.assertEqual(len(said), 1)
        self.assertIn("the user opened the chat of \"Deep dive\"", said[0])
        self.assertIn("Look at the dates too", said[0])

    async def test_write_to_the_lead_without_stopping_it(self) -> None:
        nodes = await self.working()
        self.assertTrue(await self.hub.say(self.sid, "Also count them"))
        await self.until(lambda: "LEAD HEARD: Also count them" in self.hub.active_buffers[self.sid]["text"])
        self.assertEqual(self.talk.find(self.sid, nodes["Deep dive"]["id"])["state"], "running")
        await self.talk.stop(self.sid, nodes["Deep dive"]["id"])
        await self.finished()
        self.assertFalse(await self.hub.say(self.sid, "too late"))

    async def test_stop_one_agent_and_the_rest_goes_on(self) -> None:
        nodes = await self.working()
        await self.talk.stop(self.sid, nodes["Deep dive"]["id"])
        await self.until(lambda: self.talk.find(self.sid, nodes["Deep dive"]["id"])["state"] == "stopped")
        await self.finished()
        self.assertEqual(self.talk.find(self.sid, nodes["Survey the files"]["id"])["state"], "finished")
        self.assertIn("AGENTS DONE", self.store.list_messages(self.sid)[-1]["content"])

    async def test_go_on_with_a_finished_agent_and_tell_the_lead(self) -> None:
        nodes = await self.working()
        deep = nodes["Deep dive"]["id"]
        await self.talk.stop(self.sid, deep)
        await self.finished()
        # Two at once must not open two chats.
        first, _ = await asyncio.gather(self.talk.tell(self.sid, deep, "What did you find?"), self.talk.tell(self.sid, deep, "And why?"))
        self.assertIn(first["delivery"], ("started", "live", "queued"))
        kids = self.store.child_sessions(self.sid)
        self.assertEqual([k["parent_agent"] for k in kids], [deep])
        await self.until(lambda: not self.hub.is_running(kids[0]["id"]) and not self.hub.queued_prompts.get(kids[0]["id"]))
        said = self.talk.read(self.sid, deep)["entries"]
        self.assertIn("Reading **the files** now.", [e.get("text") for e in said])
        self.assertIn("What did you find?", [e["text"] for e in said if e["who"] == "you"])
        self.assertIn("FINAL ANSWER", [e["text"] for e in said if e["who"] == "agent"][-1])
        self.assertNotIn(kids[0]["id"], [s["id"] for s in self.store.list_sessions()])
        backend = self.store.get_session(kids[0]["id"])
        self.assertEqual((backend["model"], backend["mode"]), ("claude-haiku-5-5", "plan"))
        await self.talk.to_lead(self.sid, deep)
        await self.finished()
        asked = [m["content"] for m in self.store.list_messages(self.sid) if m["role"] == "user"][-1]
        self.assertIn("I talked to your subagent \"Deep dive\"", asked)
        self.assertIn("FINAL ANSWER", asked)

    async def test_a_message_the_agent_was_too_late_for_continues_it(self) -> None:
        nodes = await self.working()
        survey = nodes["Survey the files"]["id"]  # the stand-in never runs hooks for this one
        await self.talk.tell(self.sid, survey, "One more thing")
        await self.talk.stop(self.sid, nodes["Deep dive"]["id"])
        await self.until(lambda: self.store.child_sessions(self.sid))
        await self.until(lambda: "One more thing" in self.words(survey, "you"))
        self.assertEqual(self.talk.inbox.waiting(survey), [])

    async def test_a_clone_is_a_session_the_cli_can_resume(self) -> None:
        nodes = await self.working()
        path = Path(nodes["Deep dive"]["file"])
        new = agent_chats.clone_as_session(path)
        rows = [json.loads(x) for x in (path.parent.parent.parent / f"{new}.jsonl").read_text().splitlines()]
        self.assertTrue(rows)
        self.assertTrue(all(r["sessionId"] == new and r["isSidechain"] is False and "agentId" not in r for r in rows))

    async def test_names_from_the_voice_assistant_and_kb_tool(self) -> None:
        nodes = await self.working()
        listed = await self.talk.run_command({"op": "list"})
        self.assertEqual([a["label"] for a in listed["chats"][0]["agents"]], ["Survey the files", "Deep dive"])
        self.assertIn("No agent matches", (await self.talk.run_command({"op": "tell", "agent": "nobody", "text": "x"}))["error"])
        self.assertIn("More than one", (await self.talk.run_command({"op": "show", "agent": "e"}))["error"])
        res = await self.talk.run_command({"op": "tell", "agent": "deep", "text": "Hurry up", "relay": "the user's voice assistant"})
        self.assertEqual((res["ok"], res["agent"]), (True, "Deep dive"))
        await self.until(lambda: self.words(nodes["Deep dive"]["id"], "relay") == ["Hurry up"])
        self.assertEqual(self.words(nodes["Deep dive"]["id"], "you"), [])

    async def test_kb_tool_reaches_the_running_harness(self) -> None:
        await self.working()
        loop = asyncio.create_task(self.talk.rpc_loop())
        try:
            res = await asyncio.to_thread(agent_chats.ask_harness, self.dir, {"op": "show", "agent": "Deep dive"}, 8)
        finally:
            loop.cancel()
        self.assertEqual(res["agent"], "Deep dive")
        self.assertEqual(list((self.dir / "agents" / "rpc").iterdir()), [])
        self.assertIn("didn't answer", agent_chats.ask_harness(self.dir, {"op": "list"}, 0.3)["error"])

    async def test_refusals(self) -> None:
        nodes = await self.working()
        for text in ("", "   ", "x" * 9000):
            with self.assertRaises(HTTPException):
                await self.talk.tell(self.sid, nodes["Deep dive"]["id"], text)
        other = self.store.create_session("Other", "kb", "claude", "", "plan")["id"]
        for agent in (nodes["Deep dive"]["id"], "../../etc", ""):
            with self.assertRaises(HTTPException) as caught:
                await self.talk.tell(other, agent, "hi")
            self.assertEqual(caught.exception.status_code, 404)


class OtherCli:
    """A CLI that takes no messages mid-turn: it has to be stopped and resumed."""
    id = "fake"

    def __init__(self) -> None:
        self.asked: list[tuple[str, str]] = []

    def detect(self, override_path=None):
        return {"id": "fake", "available": True, "models": [{"id": "m", "label": "M"}]}

    def get_quota(self, override_path=None):
        return {"adapter": "fake", "auth_ready": True, "source": "free", "default_status": "free", "model_quota": {}}

    def may_train(self, model):
        return False

    async def stream(self, req, cancel):
        self.asked.append((req.prompt, req.backend_session_id))
        yield StreamEvent(type="session_id", text="s1")
        yield StreamEvent(type="delta", text=f"part {len(self.asked)}")
        if len(self.asked) == 1:
            await asyncio.wait_for(cancel.wait(), 10)
        yield StreamEvent(type="done", data={})


class DelegatedTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.dir = Path(tempfile.mkdtemp(prefix="kb-delegated-"))
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.cli = OtherCli()
        reg = mock.Mock(detect_all=lambda *_a, **_k: [self.cli.detect()], get=lambda aid: self.cli if aid == "fake" else None)
        with mock.patch.dict(os.environ, {"KB_SESSION_ID": "chat1"}):
            self.job = asyncio.create_task(dispatch_subagent(
                "Count the files", adapter_id="fake", model_id="m", label="Counter", config_dir=self.dir, kb_root=KB_ROOT, registry=reg))
            for _ in range(200):
                self.node = next((n for n in run_nodes(self.dir / "agents", "chat1") if n["run"]["backend_session_id"]), None)
                if self.node or self.job.done():
                    break
                await asyncio.sleep(0.05)
        self.assertIsNotNone(self.node, self.job.done() and self.job.result())

    async def test_a_message_resumes_it_and_both_answers_reach_the_lead(self) -> None:
        self.assertEqual((self.node["label"], self.node["state"]), ("Counter", "running"))
        Inbox(self.dir / "agents").put(self.node["id"], "Skip the hidden ones")
        res = await asyncio.wait_for(self.job, 15)
        self.assertTrue(res["ok"], res)
        self.assertIn("part 1", res["output"])
        self.assertIn("part 2", res["output"])
        self.assertEqual(self.cli.asked[1][1], "s1")
        self.assertIn("The user wrote in this chat:\nSkip the hidden ones", self.cli.asked[1][0])
        self.assertEqual(run_nodes(self.dir / "agents", "chat1")[0]["state"], "finished")
        self.assertEqual([e["who"] for e in agent_chats.run_entries(Path(self.node["file"]))], ["lead", "agent", "you", "agent"])
        self.assertNotIn("KB_AGENT_ID", os.environ)

    async def test_stop(self) -> None:
        Run(self.dir / "agents", self.node["id"]).ask_stop()
        res = await asyncio.wait_for(self.job, 15)
        self.assertFalse(res["ok"])
        self.assertIn("user stopped", res["error"])
        self.assertEqual(run_nodes(self.dir / "agents", "chat1")[0]["state"], "stopped")


if __name__ == "__main__":
    unittest.main()
