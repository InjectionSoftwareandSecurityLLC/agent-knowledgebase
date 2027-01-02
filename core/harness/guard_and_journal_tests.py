"""Unit and integration tests for durable step journals, gate workflows, kb-tool CLI,
pre-router classifier, code-enforced tool guards, review queue, skill lint, and
Antigravity Gemini/Claude quota isolation."""
from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

KB_ROOT = Path(__file__).resolve().parents[2]
if str(KB_ROOT) not in sys.path:
    sys.path.insert(0, str(KB_ROOT))

from core.harness.adapters.agy import AgyAdapter, agy_quota_group  # noqa: E402
from core.harness.adapters.base import PushGuardEnv, RunRequest, build_effective_prompt  # noqa: E402
from core.harness.adapters.opencode import OpenCodeAdapter, inspect_retry_or_limit  # noqa: E402
from core.harness.capabilities import verify_parity  # noqa: E402
from core.harness.journal import SignalPendingError, StepJournal  # noqa: E402
from core.harness import kb_cli, pre_router, tool_guard  # noqa: E402
from core.harness.quota import QuotaManager, classify_provider_error, parse_model  # noqa: E402
from core.harness.review_queue import ReviewQueue, detect_turn_efficiencies  # noqa: E402
from core.skills.integrity.skill_lint import lint_kb_skills, validate_skill_content  # noqa: E402


class TestStepJournal(unittest.TestCase):
    def test_idempotent_request_and_step_replay(self):
        with tempfile.TemporaryDirectory() as td:
            j = StepJournal(td)
            r1 = j.create_or_resume("demo", request_id="req-1", inputs={"x": 1})
            r2 = j.create_or_resume("demo", request_id="req-1", inputs={"x": 2})
            self.assertEqual(r1.run_id, r2.run_id)

            calls = {"a": 0, "b": 0}

            def step_a():
                calls["a"] += 1
                return {"ok": True, "val": 42}

            def step_b():
                calls["b"] += 1
                return {"ok": True, "val": 99}

            replayed, out = r1.step_do("a", step_a)
            self.assertFalse(replayed)
            self.assertEqual(out["val"], 42)
            # Resume and verify step_a replays without executing
            r_resume = j.create_or_resume("demo", run_id=r1.run_id)
            replayed2, out2 = r_resume.step_do("a", step_a)
            self.assertTrue(replayed2)
            self.assertEqual(out2["val"], 42)
            self.assertEqual(calls["a"], 1)

            replayed_b, out_b = r_resume.step_do("b", step_b)
            self.assertFalse(replayed_b)
            self.assertEqual(out_b["val"], 99)
            r_resume.finish("completed")
            self.assertEqual(j.load_run(r1.run_id)["status"], "completed")

    def test_interrupted_unsafe_vs_safe_and_signals(self):
        with tempfile.TemporaryDirectory() as td:
            j = StepJournal(td)
            run = j.create_or_resume("side_effect")
            # Simulate a crash right after step_started for an unsafe step
            j.append_event(run.run_id, {"event": "step_started", "step": "send_email", "replay": "unsafe"})
            replayed, out = run.step_do("send_email", lambda: {"ok": True}, replay="unsafe")
            self.assertFalse(replayed)
            self.assertEqual(out["status"], "interrupted")

            # Signals: park then resolve
            with self.assertRaises(SignalPendingError):
                run.wait_signal("approve_push", "Approve push to origin?")
            self.assertEqual(j.load_run(run.run_id)["status"], "waiting_signal")
            j.resolve_signal(run.run_id, "approve_push", "yes")
            val = run.wait_signal("approve_push", "Approve push to origin?")
            self.assertEqual(val, "yes")


class TestKbCliAndPreRouter(unittest.TestCase):
    def test_search_read_tasks(self):
        res = kb_cli.cmd_search(KB_ROOT, "subagent", kind="wiki", limit=5)
        self.assertTrue(res["ok"])
        self.assertGreaterEqual(res["count"], 1)
        first = res["hits"][0]["path"]

        meta = kb_cli.cmd_read(KB_ROOT, first, meta_only=True)
        self.assertTrue(meta["ok"])
        self.assertIn("headings", meta)

        # Its own task list: a fresh clone has no core/tasks.md until setup creates it.
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "core").mkdir()
            (Path(td) / "core" / "tasks.md").write_text("# Tasks\n\n## Now\n- [ ] Example\n", encoding="utf-8")
            tasks = kb_cli.cmd_tasks(Path(td), status="all")
        self.assertTrue(tasks["ok"])
        self.assertGreaterEqual(tasks["item_count"], 1)

    def test_pre_router_classification(self):
        self.assertIsNone(pre_router.classify_intent("Refactor the CSS grid in app.css"))
        r_tasks = pre_router.classify_intent("What's next on the task list?")
        self.assertEqual(r_tasks["intent"], "tasks")
        r_wiki = pre_router.classify_intent("What does the wiki say about subagent architecture?")
        self.assertEqual(r_wiki["intent"], "search")
        self.assertEqual(r_wiki["kind"], "wiki")

        routed = pre_router.pre_route_prompt("Search the wiki for subagent", KB_ROOT)
        self.assertIsNotNone(routed)
        self.assertIn("[KB-TOOL PRE-ROUTED: search", routed["context_block"])


class TestToolGuard(unittest.TestCase):
    def test_blocks_wiki_and_skills_allows_core(self):
        # Structured tool call targeting wiki/
        blk = tool_guard.check_tool_call("Grep", {"path": "wiki", "pattern": "foo"}, str(KB_ROOT), KB_ROOT)
        self.assertIsNotNone(blk)
        self.assertIn("kb-tool search", blk)

        # Structured tool call targeting skills/
        blk2 = tool_guard.check_tool_call("Glob", {"pattern": "skills/**/*.md"}, str(KB_ROOT), KB_ROOT)
        self.assertIsNotNone(blk2)
        self.assertIn("kb-tool search", blk2)

        # Structured tool call targeting core/ -> ALLOWED
        ok = tool_guard.check_tool_call("Grep", {"path": "core/harness", "pattern": "quota"}, str(KB_ROOT), KB_ROOT)
        self.assertIsNone(ok)

        # Shell sweep over wiki/ -> BLOCKED
        sblk = tool_guard.check_shell_command("rg -n 'something' wiki/", str(KB_ROOT), KB_ROOT)
        self.assertIsNotNone(sblk)
        self.assertIn("kb-tool search", sblk)

        # Shell sweep over core/ -> ALLOWED
        sok = tool_guard.check_shell_command("rg -n 'quota' core/harness", str(KB_ROOT), KB_ROOT)
        self.assertIsNone(sok)

    def test_blocks_live_harness_self_restart_allows_inspection(self):
        # Agent attempting to restart or kill the live KB Harness mid-turn -> BLOCKED
        for cmd in (
            "curl -s -X POST http://127.0.0.1:8787/api/system/restart -d '{}'",
            ".venv/bin/python -c \"urllib.request.urlopen('http://127.0.0.1:8787/api/system/restart')\"",
            "launchctl kickstart -k gui/501/com.kb.harness",
            "systemctl --user restart kb-harness",
            "pkill -f core.harness.server",
            "kill $(cat ~/.config/kb-harness/server.pid)",
        ):
            blk = tool_guard.check_shell_command(cmd, str(KB_ROOT), KB_ROOT)
            self.assertIsNotNone(blk, f"Expected block for: {cmd}")
            self.assertIn("Restart", blk)

        # Read-only code inspection mentioning /api/system/restart -> ALLOWED
        for ok_cmd in (
            "grep -rn '/api/system/restart' core/harness/",
            "git diff core/harness/server.py | grep -n '/api/system/restart'",
            "sed -n '2390,2410p' core/harness/server.py",
        ):
            self.assertIsNone(tool_guard.check_shell_command(ok_cmd, str(KB_ROOT), KB_ROOT), ok_cmd)

    def test_push_guard_env_injects_kb_tool_and_shims(self):
        req = RunRequest(
            session_id="s1",
            prompt="hello",
            workspace_path=str(KB_ROOT),
            kb_root=str(KB_ROOT),
            pre_routed_context="[KB-TOOL PRE-ROUTED: tasks]",
        )
        eff = build_effective_prompt(req)
        self.assertIn("[KB-HARNESS TOOLS]", eff)
        self.assertIn("[KB-TOOL PRE-ROUTED: tasks]", eff)

        with PushGuardEnv(allow_push=False, req=req) as env:
            # kb-tool runs cleanly via PATH shim
            r_ok = subprocess.run(
                ["kb-tool", "read", "AGENTS.md", "--meta-only", "--json"],
                cwd=str(KB_ROOT),
                env=env,
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(r_ok.returncode, 0, r_ok.stderr)
            self.assertTrue(json.loads(r_ok.stdout)["ok"])

            # grep over wiki/ is blocked by PATH shim (exit 126)
            r_blk = subprocess.run(
                ["grep", "-rn", "subagent", "wiki"],
                cwd=str(KB_ROOT),
                env=env,
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(r_blk.returncode, 126)
            self.assertIn("KB-HARNESS TOOL GUARD", r_blk.stderr)


class _FakeRegistry:
    def __init__(self, adapter):
        self._a = adapter

    def get(self, aid):
        return self._a if aid == self._a.id else None


class _FakeAgyAdapter:
    id = "agy"

    def __init__(self, quota_payload):
        self._q = quota_payload

    def get_quota(self, override_path=None):
        return dict(self._q)


class TestAgyQuotaIsolation(unittest.TestCase):
    def test_agy_quota_group_mapping(self):
        self.assertEqual(agy_quota_group("claude-opus-5-5-high"), "3p")
        self.assertEqual(agy_quota_group("claude-sonnet-5-5-medium"), "3p")
        self.assertEqual(agy_quota_group("claude-fable-5-2-high"), "3p")
        self.assertEqual(agy_quota_group("gemini-4-neon-medium"), "gemini")
        self.assertEqual(agy_quota_group("gemini-helium-high"), "gemini")
        self.assertEqual(agy_quota_group("gemini-pro-orchestrator-neon"), "gemini")

        p1 = parse_model("agy", "gemini-helium-high", "Gemini Helium (High)")
        self.assertEqual(p1["family"], "gemini-helium")
        self.assertEqual(p1["tier"], "strong")
        p2 = parse_model("agy", "gemini-pro-orchestrator-neon", "Orchestrator (Neon)")
        self.assertEqual(p2["family"], "gemini-pro-orchestrator-neon")

    def test_group_scoped_cooldown_isolation(self):
        with tempfile.TemporaryDirectory() as td:
            qm = QuotaManager(Path(td))
            future = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=10)).isoformat()
            qm.record_rate_limit(
                "agy",
                "claude-opus-5-5-high",
                "Third-party quota reached. Please switch to Gemini models.",
                reset_time=future,
            )
            # Another 3p Claude model on agy shares the cooldown
            self.assertIsNotNone(qm.active_cooldown("agy", "claude-sonnet-5-5-medium"))
            # Gemini models on agy are NOT cooled down
            self.assertIsNone(qm.active_cooldown("agy", "gemini-4-neon-medium"))
            # Native Claude Code adapter is NOT cooled down
            self.assertIsNone(qm.active_cooldown("claude", "claude-opus-5-5-high"))

            # Now cool down Gemini on agy; verify 3p cooldown stays distinct and clearing Gemini doesn't clear 3p
            qm.record_rate_limit("agy", "gemini-4-neon-medium", "Individual quota reached.", reset_time=future)
            self.assertIsNotNone(qm.active_cooldown("agy", "gemini-4-carbon-medium"))
            qm.record_success("agy", "gemini-4-neon-medium")
            self.assertIsNone(qm.active_cooldown("agy", "gemini-4-carbon-medium"))
            self.assertIsNotNone(qm.active_cooldown("agy", "claude-sonnet-5-5-medium"))

    def test_live_reset_never_bleeds_across_agy_groups(self):
        with tempfile.TemporaryDirectory() as td:
            qm = QuotaManager(Path(td))
            t_3p = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=36)).isoformat()
            t_gem = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=4)).isoformat()
            payload = {
                "adapter": "agy",
                "source": "live_cli",
                "buckets": [
                    {"id": "3p-weekly", "group": "Claude and GPT models", "quota_group": "3p", "remaining": 0.0, "reset_time": t_3p},
                    {"id": "gemini-5h", "group": "Gemini Models", "quota_group": "gemini", "remaining": 0.85, "reset_time": t_gem},
                ],
                "model_quota": {
                    "claude-opus-5-5-high": {"quota_group": "3p", "remaining": 0.0, "reset_time": t_3p},
                    "gemini-4-neon-medium": {"quota_group": "gemini", "remaining": 0.85, "reset_time": t_gem},
                },
            }
            reg = _FakeRegistry(_FakeAgyAdapter(payload))
            # Gemini model must NOT inherit the 36h 3p reset time
            self.assertIsNone(qm.live_reset(reg, "agy", "gemini-4-neon-medium"))
            # 3p model DOES get the 36h 3p reset time
            self.assertIsNotNone(qm.live_reset(reg, "agy", "claude-opus-5-5-high"))


class TestOpenCodeCapAndStallDetection(unittest.TestCase):
    def test_retry_and_cap_classification(self):
        self.assertEqual(classify_provider_error("Free usage exceeded for today"), "rate_limit")
        self.assertEqual(classify_provider_error("OpenCode stalled — model appears capped"), "rate_limit")
        self.assertEqual(classify_provider_error("Daily limit reached"), "rate_limit")

        kind, msg, _ = inspect_retry_or_limit({
            "type": "session.status",
            "properties": {"status": {"type": "retry", "attempt": 1, "message": "429 Too Many Requests"}},
        })
        self.assertEqual(kind, "rate_limit")
        self.assertIn("429", msg)

        kind2, _, att2 = inspect_retry_or_limit({"type": "retry", "attempt": 2, "message": "Temporary hiccup"})
        self.assertEqual(kind2, "retry")
        self.assertEqual(att2, 2)

    def test_opencode_stream_aborts_fast_on_stderr_429_instead_of_hanging(self):
        import asyncio
        import stat
        import time

        with tempfile.TemporaryDirectory() as td:
            fake_bin = Path(td) / "opencode"
            fake_bin.write_text(
                "#!/usr/bin/env bash\n"
                "echo 'Error: 429 Too Many Requests (Free usage exceeded)' >&2\n"
                "sleep 30\n",
                encoding="utf-8",
            )
            os.chmod(fake_bin, stat.S_IRWXU)

            ad = OpenCodeAdapter()
            req = RunRequest(
                session_id="oc-test",
                prompt="hi",
                workspace_path=td,
                kb_root="",
                model="opencode/deepseek-v4.1-flash-free",
                binary_override=str(fake_bin),
            )

            async def _collect():
                evs = []
                async for ev in ad.stream(req, asyncio.Event()):
                    evs.append(ev)
                return evs

            t0 = time.monotonic()
            events = asyncio.run(_collect())
            elapsed = time.monotonic() - t0
            self.assertLess(elapsed, 5.0, f"Expected fast abort, took {elapsed:.1f}s")
            errs = [e.text for e in events if e.type == "error"]
            self.assertTrue(any("429" in m or "Free usage exceeded" in m for m in errs), errs)

    def test_quota_board_surfaces_capped_opencode_model(self):
        with tempfile.TemporaryDirectory() as td:
            qm = QuotaManager(Path(td))
            mid = "opencode/deepseek-v4.1-flash-free"
            qm.record_usage("opencode", mid, {"requests": 42, "input_tokens": 1000, "output_tokens": 200, "total_tokens": 1200})
            qm.record_rate_limit("opencode", mid, "Free usage exceeded")

            fake_oc = _FakeAgyAdapter({
                "adapter": "opencode",
                "source": "model_list",
                "auth_ready": True,
                "plan": "OpenCode",
                "buckets": [{"id": "opencode-zen", "group": "OpenCode · Zen", "label": "Zen free models · no login", "status": "free"}],
                "model_quota": {mid: {"group": "OpenCode · Zen", "remaining": None, "status": "free"}},
            })
            fake_oc.id = "opencode"
            snap = qm.snapshot_all(
                _FakeRegistry(fake_oc),
                [{"id": "opencode", "available": True, "models": [{"id": mid, "label": mid}]}],
            )["opencode"]
            cap_buckets = [b for b in snap["buckets"] if b["id"].startswith("opencode-cap-")]
            self.assertEqual(len(cap_buckets), 1)
            self.assertEqual(cap_buckets[0]["status"], "exhausted")
            self.assertIn("capped (baselining)", cap_buckets[0]["label"])
            self.assertIn("42 reqs today", cap_buckets[0]["description"])


class TestPhase2ReviewQueueAndSkillLint(unittest.TestCase):
    def test_review_queue_lifecycle_and_ledger_apply(self):
        with tempfile.TemporaryDirectory() as td:
            qpath = Path(td) / "review_queue.json"
            fake_kb = Path(td) / "kb"
            (fake_kb / "core").mkdir(parents=True)
            ledger = fake_kb / "core" / "efficiency_ledger.md"
            ledger.write_text("# Ledger\n", encoding="utf-8")

            rq = ReviewQueue(qpath)
            item = rq.propose(
                kind="efficiency",
                title="Automate YAML header check",
                summary="Replace manual YAML inspection with a script.",
                evidence="Ran 5 manual reads in one turn.",
            )
            self.assertEqual(len(rq.list_items(status="pending")), 1)
            res = rq.decide(item["id"], status="approved", note="yay", kb_root=fake_kb, apply_ledger=True)
            self.assertTrue(res["applied"])
            self.assertEqual(len(rq.list_items(status="pending")), 0)
            self.assertEqual(len(rq.list_items(status="approved")), 1)
            self.assertIn("Automate YAML header check", ledger.read_text(encoding="utf-8"))

    def test_zero_token_turn_efficiency_detector(self):
        # Quiet on short turns
        self.assertEqual(detect_turn_efficiencies([{"name": "read_file", "label": "Read a.md"}]), [])
        # Fires on heavy reads + repeated shell + error churn
        steps = (
            [{"name": "read_file", "label": f"Read f{i}.md", "state": "done"} for i in range(6)]
            + [{"name": "run_command", "label": "Run: pytest", "state": "error"} for _ in range(3)]
        )
        hints = detect_turn_efficiencies(steps)
        kinds = {h["title"] for h in hints}
        self.assertIn("Heavy raw file reading in one turn", kinds)
        self.assertIn("Repeated shell command pattern", kinds)
        self.assertIn("Repeated tool errors in one turn", kinds)

    def test_skill_lint_caps_and_log_detection(self):
        # Hard size cap error
        big = "---\nname: big\n---\n" + ("x" * 12500)
        f_big = validate_skill_content(big, rel_path="skills/engineering/big/SKILL.md", strict=True)
        self.assertTrue(any(f["severity"] == "error" and "hard cap" in f["message"] for f in f_big))

        # Router description hard cap error
        long_desc = "---\nname: eng\ndescription: " + ("word " * 160) + "\n---\n# Router\n"
        f_router = validate_skill_content(long_desc, rel_path="skills/engineering/SKILL.md", is_router=True)
        self.assertTrue(any(f["severity"] == "error" and "Router description" in f["message"] for f in f_router))

        # Log-shaped skill warning
        log_skill = (
            "---\nname: diary\n---\n# Diary\n"
            "- 2026-12-17: In this session we tried option A then failed.\n"
            "- 2026-12-18: Earlier today we fixed the bug.\n"
            "- 2026-12-19: Today we fixed another thing.\n"
        )
        f_log = validate_skill_content(log_skill, rel_path="skills/engineering/diary/SKILL.md")
        self.assertTrue(any("lessons, not logs" in f["message"] for f in f_log))

        # Live KB lint has 0 errors in standard mode
        live = lint_kb_skills(KB_ROOT, strict=False)
        self.assertTrue(live["ok"], live["findings"])


class TestPhase3PiPackageAndParity(unittest.TestCase):
    def test_parity_contract_passes_with_zero_gaps(self):
        res = verify_parity(KB_ROOT)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["missing_assets"], [])
        self.assertEqual(res["gaps"], [])
        self.assertIn("native_tool", res["matrix"]["pi"]["native_kb_tools"])

    def test_kb_cli_journal_checkpoint_and_signal_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            env = dict(os.environ, KB_JOURNAL_DIR=td)
            py = sys.executable
            cli = str(KB_ROOT / "core" / "harness" / "kb_cli.py")

            def _run(*args):
                r = subprocess.run([py, "-I", cli, *args, "--json"], env=env, capture_output=True, text=True, timeout=15)
                self.assertEqual(r.returncode, 0, r.stderr)
                return json.loads(r.stdout)

            st = _run("journal", "start", "research-pass", "--request-id", "req-p3")
            rid = st["run_id"]
            cp1 = _run("journal", "checkpoint", rid, "fetch", "--output", '{"urls": 3}')
            self.assertFalse(cp1["replayed"])
            cp2 = _run("journal", "checkpoint", rid, "fetch", "--output", '{"urls": 99}')
            self.assertTrue(cp2["replayed"])
            self.assertEqual(cp2["output"]["urls"], 3)

            pk = _run("journal", "park", rid, "approve_draft", "Ready to promote draft?")
            self.assertEqual(pk["run"]["status"], "waiting_signal")
            rs = _run("journal", "resolve", rid, "approve_draft", "yes")
            self.assertEqual(rs["run"]["status"], "running")
            fn = _run("journal", "finish", rid)
            self.assertEqual(fn["run"]["status"], "completed")

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_pi_extension_registers_native_tools_and_blocks_wiki_sweep(self):
        ext = KB_ROOT / "core" / "harness" / "pi_package" / "extensions" / "kb-tools.mjs"
        self.assertTrue(ext.is_file())
        # Load the ESM extension in Node with a mock `pi` object and verify tool registration + hook block
        script = (
            "import mod from " + json.dumps(ext.as_uri()) + ";\n"
            "const tools = [], handlers = {};\n"
            "const pi = { registerTool: (t) => tools.push(t.name), on: (ev, fn) => { handlers[ev] = fn; } };\n"
            "mod(pi);\n"
            "const blk = await handlers.tool_call({ toolName: 'grep', input: { path: 'wiki', pattern: 'x' } }, { cwd: process.env.KB_HARNESS_KB_ROOT });\n"
            "console.log(JSON.stringify({ tools, blocked: !!(blk && blk.block), reason: blk && blk.reason }));\n"
        )
        env = dict(os.environ, KB_HARNESS_KB_ROOT=str(KB_ROOT), KB_GUARD_PYTHON=sys.executable)
        r = subprocess.run(["node", "--input-type=module", "-e", script], env=env, capture_output=True, text=True, timeout=15)
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads(r.stdout.strip())
        for name in ("kb_search", "kb_read", "kb_tasks", "kb_gate", "kb_review", "kb_journal"):
            self.assertIn(name, data["tools"])
        self.assertTrue(data["blocked"])
        self.assertIn("kb-tool search", data["reason"])

    def test_pi_tool_execution_events_are_expandable(self):
        import asyncio
        import stat
        from core.harness.adapters.base import RunRequest
        from core.harness.adapters.pi import PiAdapter

        with tempfile.TemporaryDirectory() as td:
            fake_pi = Path(td) / "fake-pi"
            fake_pi.write_text(
                "#!/usr/bin/env python3\n"
                "import json, sys\n"
                "for line in sys.stdin:\n"
                "    rec = json.loads(line)\n"
                "    if rec.get('type') == 'prompt':\n"
                "        print(json.dumps({'type':'response','command':'prompt','success':True}), flush=True)\n"
                "        print(json.dumps({'type':'message_update','assistantMessageEvent':{'type':'toolcall_start','toolName':'bash'}}), flush=True)\n"
                "        print(json.dumps({'type':'tool_execution_start','toolCallId':'call_1','toolName':'bash','args':{'command':'echo hello'}}), flush=True)\n"
                "        print(json.dumps({'type':'tool_execution_update','toolCallId':'call_1','toolName':'bash','partialResult':{'content':[{'type':'text','text':'hel'}]}}), flush=True)\n"
                "        print(json.dumps({'type':'tool_execution_end','toolCallId':'call_1','toolName':'bash','result':{'content':[{'type':'text','text':'hello'}]},'isError':False,'durationMs':350}), flush=True)\n"
                "        print(json.dumps({'type':'agent_settled'}), flush=True)\n"
                "        break\n",
                encoding="utf-8",
            )
            fake_pi.chmod(fake_pi.stat().st_mode | stat.S_IXUSR)
            req = RunRequest(
                session_id="s-pi-tool",
                prompt="hi",
                workspace_path=td,
                kb_root=td,
                model="colab-deepseek/deepseek-v4-pro-9b-uncensored",
                mode="edit",
                binary_override=str(fake_pi),
            )

            async def _run():
                return [ev async for ev in PiAdapter().stream(req, asyncio.Event())]

            evs = asyncio.run(_run())
            tools = [e for e in evs if e.type == "tool"]
            self.assertEqual(len(tools), 3)
            self.assertEqual(tools[0].data["id"], "call_1")
            self.assertEqual(tools[0].data["command"], "echo hello")
            self.assertEqual(tools[0].data["detail"], "$ echo hello")
            self.assertEqual(tools[0].data["state"], "active")
            self.assertEqual(tools[1].data["output"], "hel")
            self.assertEqual(tools[2].data["state"], "done")
            self.assertEqual(tools[2].data["output"], "hello")
            self.assertEqual(tools[2].data["duration"], 0.35)

    def test_pi_stream_uses_session_path_and_sums_usage(self):
        import asyncio
        import stat
        from core.harness.adapters.base import RunRequest
        from core.harness.adapters.pi import PiAdapter

        with tempfile.TemporaryDirectory() as td:
            fake_pi = Path(td) / "fake-pi"
            argv_log = Path(td) / "argv.json"
            fake_pi.write_text(
                "#!/usr/bin/env python3\n"
                "import json, sys\n"
                f"open({str(argv_log)!r}, 'w').write(json.dumps(sys.argv[1:]))\n"
                "for line in sys.stdin:\n"
                "    rec = json.loads(line)\n"
                "    if rec.get('type') == 'prompt':\n"
                "        print(json.dumps({'type':'response','command':'prompt','success':True}), flush=True)\n"
                "        print(json.dumps({'type':'message_end','message':{'role':'assistant','usage':{'input':10,'output':2,'cacheRead':1,'totalTokens':13}}}), flush=True)\n"
                "        print(json.dumps({'type':'message_end','message':{'role':'assistant','usage':{'input':20,'output':3,'totalTokens':23}}}), flush=True)\n"
                "        print(json.dumps({'type':'agent_end','messages':[]}), flush=True)\n",
                encoding="utf-8",
            )
            fake_pi.chmod(fake_pi.stat().st_mode | stat.S_IXUSR)
            req = RunRequest(
                session_id="s-pi-usage",
                prompt="hi",
                workspace_path=td,
                kb_root=td,
                mode="edit",
                binary_override=str(fake_pi),
            )

            async def _run():
                return [ev async for ev in PiAdapter().stream(req, asyncio.Event())]

            evs = asyncio.run(_run())
            args = json.loads(argv_log.read_text(encoding="utf-8"))
            self.assertNotIn("--session-id", args)
            self.assertIn("--session", args)
            session_arg = args[args.index("--session") + 1]
            self.assertTrue(session_arg.endswith(".jsonl"))
            sid_ev = next(e for e in evs if e.type == "session_id")
            self.assertEqual(sid_ev.text, session_arg)
            usage_evs = [e for e in evs if e.type == "usage"]
            self.assertEqual(len(usage_evs), 2)
            self.assertEqual(usage_evs[0].data, {
                "input_tokens": 10, "output_tokens": 2, "cached_tokens": 1, "total_tokens": 13, "requests": 1,
            })
            self.assertEqual(usage_evs[1].data, {
                "input_tokens": 30, "output_tokens": 5, "cached_tokens": 1, "total_tokens": 36, "requests": 2,
            })
            self.assertEqual(evs[-1].type, "done")

    def test_pi_discovers_effort_variants_and_passes_thinking(self):
        import asyncio
        import stat
        from core.harness.adapters.base import RunRequest
        from core.harness.adapters.pi import PiAdapter, _discover_pi_models, _PI_MODELS_CACHE

        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            (home / "auth.json").write_text(json.dumps({"google": {"type": "api_key", "key": "dummy"}}), encoding="utf-8")
            fake_pi = home / "fake-pi"
            argv_log = home / "argv.json"
            fake_pi.write_text(
                "#!/usr/bin/env python3\n"
                "import json, sys\n"
                "if '--list-models' in sys.argv:\n"
                "    print('provider model context max-out thinking images')\n"
                "    print('google gemini-4-neon 1M 64K yes no')\n"
                "    print('google gemini-3.8-flash 1M 64K no no')\n"
                "    sys.exit(0)\n"
                f"open({str(argv_log)!r}, 'w').write(json.dumps(sys.argv[1:]))\n"
                "for line in sys.stdin:\n"
                "    rec = json.loads(line)\n"
                "    if rec.get('type') == 'prompt':\n"
                "        print(json.dumps({'type':'response','command':'prompt','success':True}), flush=True)\n"
                "        print(json.dumps({'type':'agent_end','messages':[]}), flush=True)\n",
                encoding="utf-8",
            )
            fake_pi.chmod(fake_pi.stat().st_mode | stat.S_IXUSR)
            env = {
                "PI_CODING_AGENT_DIR": str(home),
                "KB_HARNESS_CONFIG_DIR": str(home / "config"),
            }
            _PI_MODELS_CACHE.clear()
            with mock.patch.dict(os.environ, env):
                ms = _discover_pi_models(str(fake_pi))
                ids = {m["id"] for m in ms}
                self.assertIn("google/gemini-4-neon", ids)
                for lvl in ("low", "medium", "high", "xhigh"):
                    self.assertIn(f"google/gemini-4-neon-{lvl}", ids)
                self.assertNotIn("google/gemini-3.8-flash-low", ids)
                variant = next(m for m in ms if m["id"] == "google/gemini-4-neon-high")
                self.assertEqual(variant.get("effort"), "high")
                self.assertEqual(variant.get("short_label"), "gemini-4-neon (High)")

                req = RunRequest(
                    session_id="s-pi-effort",
                    prompt="hi",
                    workspace_path=td,
                    kb_root=td,
                    mode="edit",
                    model="google/gemini-4-neon-xhigh",
                    binary_override=str(fake_pi),
                )

                async def _run():
                    return [ev async for ev in PiAdapter().stream(req, asyncio.Event())]

                asyncio.run(_run())
            _PI_MODELS_CACHE.clear()
            args = json.loads(argv_log.read_text(encoding="utf-8"))
            self.assertEqual(args[args.index("--provider") + 1], "google")
            self.assertEqual(args[args.index("--model") + 1], "gemini-4-neon")
            self.assertEqual(args[args.index("--thinking") + 1], "xhigh")

    def test_agy_step_update_includes_command_path_and_output(self):
        from core.harness.adapters.agy import _extract_stream_text

        evs = _extract_stream_text({
            "event": "step_update",
            "step_update": {
                "step_type": "tool",
                "step_index": 2,
                "state": "DONE",
                "duration_seconds": 1.5,
                "tool_name": "run_command",
                "tool_info": {
                    "parameters": {"CommandLine": "ls -la", "toolSummary": "List files"},
                    "output": "README.md\n",
                },
            },
        })
        self.assertEqual(len(evs), 1)
        self.assertEqual(evs[0].data["command"], "ls -la")
        self.assertEqual(evs[0].data["output"], "README.md\n")
        self.assertEqual(evs[0].data["state"], "done")


if __name__ == "__main__":
    unittest.main()
