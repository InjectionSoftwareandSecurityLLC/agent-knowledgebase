"""Disk watchdog: the halt, what may run during it, the hook every agent calls, and the harness side."""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from collections import defaultdict, namedtuple
from pathlib import Path
from unittest import mock

KB_ROOT = Path(__file__).resolve().parents[2]
if str(KB_ROOT) not in sys.path:
    sys.path.insert(0, str(KB_ROOT))

from core.harness import capabilities, disk_api, disk_cleanup as dc, disk_watchdog as dw, gate_workflow
from core.harness.adapters import base
from core.harness.adapters.gemini import ensure_claims_hook
from core.harness.subagent import dispatch_subagent

Usage = namedtuple("Usage", "total used free")
SCRIPT = str(KB_ROOT / "core" / "harness" / "disk_watchdog.py")


def disk(free_gb, total_gb=500):
    return mock.patch.object(dw.shutil, "disk_usage",
                             lambda _p: Usage(int(total_gb * dw.GB), 0, int(free_gb * dw.GB)))


class Base(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.dir = Path(td.name).resolve()
        env = {k: v for k, v in os.environ.items() if not k.startswith("KB_DISK_")}
        env["KB_HARNESS_CONFIG_DIR"] = str(self.dir / "cfg")
        p = mock.patch.dict(os.environ, env, clear=True)
        p.start()
        self.addCleanup(p.stop)


class HaltTests(Base):
    def test_levels_and_floor(self):
        for free, level in ((50, "ok"), (20, "ok"), (19, "warn"), (10, "warn"), (9.9, "halt")):
            with self.subTest(free), disk(free):
                self.assertEqual(dw.status(latch=False)["level"], level)

    def test_halt_stays_on_until_resumed_with_room_to_spare(self):
        with disk(9):
            self.assertTrue(dw.status()["halted"])
        with disk(12):
            self.assertTrue(dw.status()["halted"])
            self.assertFalse(dw.resume()["ok"])
        with disk(40):
            self.assertTrue(dw.status()["halted"], "free space alone must not clear it")
            self.assertTrue(dw.resume()["ok"])
            self.assertEqual(dw.status()["level"], "ok")
        events = [json.loads(x)["event"] for x in dw.history_path().read_text().splitlines()]
        self.assertEqual(events, ["halt", "resume"])

    def test_a_damaged_halt_file_still_halts(self):
        dw.latch_path().parent.mkdir(parents=True)
        dw.latch_path().write_text("{oops")
        with disk(100):
            self.assertTrue(dw.status()["halted"])

    def test_only_the_home_volume_counts_when_small_or_read_only(self):
        sizes = {"/home": (500, 100), "/stick": (8, 1), "/data": (900, 5)}
        real_stat = os.stat
        with mock.patch.object(dw.shutil, "disk_usage", lambda p: Usage(sizes[str(p)][0] * dw.GB, 0, sizes[str(p)][1] * dw.GB)), \
             mock.patch.object(dw.Path, "exists", lambda _s: True), \
             mock.patch.object(dw.os, "stat", lambda p, *a, **k: mock.Mock(st_dev=str(p)) if str(p) in sizes else real_stat(p, *a, **k)):
            self.assertEqual(dw.measure(["/home", "/stick"])[2], "/home")
            self.assertEqual(dw.measure(["/stick"])[2], "/stick")
            self.assertEqual(dw.measure(["/home", "/data"])[2], "/data")
            with mock.patch.object(dw, "_read_only", lambda p: str(p) == "/data"):
                self.assertEqual(dw.measure(["/home", "/data"])[2], "/home")

    def test_resume_needs_a_terminal(self):
        r = subprocess.run([sys.executable, "-I", SCRIPT, "resume"], capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 2)


class ToolRuleTests(Base):
    ALLOWED = [
        "df -h", "du -sh ~/Library/Caches/* | sort -h | tail", "ls -la /tmp && cat /tmp/x 2>/dev/null",
        "find /tmp/old -name '*.log' -size +1M", "docker system df", "git status", "git -C /x log",
        "tmutil listlocalsnapshots /", "kb-tool disk review", "kill 123", "du -sh /x 2>&1 | head",
        f"python3 {SCRIPT} review --deep", f"python3 -I {SCRIPT} pending", "kb-tool disk propose ~/x --why 'old build'",
    ]
    REFUSED = [
        "npm install", "npm run build", "pytest -q", "git commit -m x", "git clone https://x", "docker build .",
        "docker run x", "curl -O https://x", "python3 -c 'print(1)'", "echo hi > /tmp/f", "cat a >> b",
        "echo $(curl x)", "echo `curl x`", "(curl x)", "true &&(curl x)", "ls; curl x", "ls\ncurl x",
        "ls a#b; curl x", "find . -exec curl x ;", "sudo rm -rf /tmp/x", "xargs rm", "brew install x", "uv pip install x",
        "rm -rf ~/Library/Caches/pip", "cd /tmp && rm -rf old", "find /tmp/old -delete", "docker system prune -f",
        "npm cache clean --force", "tmutil deletelocalsnapshots 2026-12-23-135600", "git worktree remove x",
        "kb-tool disk approve", f"python3 {SCRIPT} approve", "python3 /tmp/disk_watchdog.py review",
        "kb-tool disk resume", f"python3 {SCRIPT} resume", "kb-tool gate", "kb-tool delegate --prompt x",
        "rm 'unclosed",
    ]

    def test_shell_during_a_halt(self):
        for cmd in self.ALLOWED:
            with self.subTest(allowed=cmd):
                self.assertIsNone(dw.check_halted_shell(cmd, "/tmp"))
        for cmd in self.REFUSED:
            with self.subTest(refused=cmd):
                self.assertTrue(dw.check_halted_shell(cmd, "/tmp"))

    def test_other_tools(self):
        with disk(5):
            st = dw.status()
        for t in ("Read", "Grep", "Glob", "read_file", "TodoWrite", "kb_search", "TaskStop"):
            self.assertIsNone(dw.check_tool(t, {}, st), t)
        for t in ("Write", "Edit", "Agent", "Task", "write_file", "apply_patch", "WebFetch", "mcp__x__y", "kb_gate", ""):
            self.assertIn("DISK HALT", dw.check_tool(t, {}, st), t)

    def test_nothing_is_refused_without_a_halt(self):
        with disk(50):
            st = dw.status()
        self.assertIsNone(dw.check_tool("Bash", {"command": "npm install"}, st))
        self.assertIsNone(dw.check_tool("Write", {"content": "kb-tool disk resume, disk_halt.json"}, st))


class HookTests(Base):
    def hook(self, payload, halted=True):
        env = dict(os.environ, KB_DISK_HALT_GB="10000000" if halted else "0")
        return subprocess.run([sys.executable, "-I", SCRIPT, "hook"], input=json.dumps(payload), env=env,
                              capture_output=True, text=True, timeout=20)

    def test_every_agents_payload(self):
        shells = [{"tool_name": "Bash", "tool_input": {"command": "npm install"}},
                  {"tool_name": "run_shell_command", "tool_input": {"command": "npm install"}},
                  {"tool_name": "bash", "tool_input": {"command": "npm install"}, "cwd": "/tmp"}]
        for p in shells:
            self.assertEqual(self.hook(p, halted=False).returncode, 0)
            self.assertFalse(dw.latch_path().exists())
        for p in shells:
            r = self.hook(p)
            self.assertEqual(r.returncode, 2)
            self.assertIn("DISK HALT", r.stderr)
        self.assertTrue(dw.latch_path().exists(), "the first hook to see it turns the halt on for everyone")
        self.assertEqual(self.hook({"tool_name": "Bash", "tool_input": {"command": "df -h"}}).returncode, 0)

    def test_antigravity_gets_json(self):
        p = {"toolCall": {"name": "run_command", "args": {"CommandLine": "npm install", "Cwd": "/tmp"}}}
        self.assertEqual(json.loads(self.hook(p, halted=False).stdout), {})
        self.assertEqual(json.loads(self.hook(p).stdout)["decision"], "deny")

    def test_garbage_never_blocks_a_healthy_machine(self):
        for raw in ("", "nope", "[]"):
            r = subprocess.run([sys.executable, "-I", SCRIPT, "hook"], input=raw, capture_output=True, text=True,
                               env=dict(os.environ, KB_DISK_HALT_GB="0"))
            self.assertEqual(r.returncode, 0)

    def test_gemini_settings_carry_the_hook_for_every_tool(self):
        path = self.dir / "settings.json"
        self.assertEqual(ensure_claims_hook(path), "")
        groups = json.loads(path.read_text())["hooks"]["BeforeTool"]
        self.assertTrue(any(g["matcher"] == ".*" and "disk_watchdog.py" in g["hooks"][0]["command"] for g in groups))


class ApprovalTests(Base):
    """Nothing is deleted without a stored yes, and only what the yes was about."""

    def setUp(self):
        super().setUp()
        home = self.dir / "home"
        for name in ("junk", "keep", "other"):
            (home / name).mkdir(parents=True)
            (home / name / "f").write_text("x")
        p = mock.patch.object(dw.Path, "home", lambda: home)
        p.start()
        self.addCleanup(p.stop)
        self.home = home

    def ids(self, *names):
        return [r["id"] for r in dc.propose([str(self.home / n) for n in names], "test")]

    def test_only_a_stored_yes_deletes(self):
        junk, keep, other = self.ids("junk", "keep", "other")
        self.assertFalse(any(r["ok"] for r in dc.run([junk, keep, other, "p-nope"])))
        approved = dc.decide([junk], [keep], "maintainer")
        self.assertEqual(approved, [junk])
        results = dc.run([junk, keep, other])
        self.assertEqual([r["ok"] for r in results], [True, False, False])
        self.assertEqual(sorted(p.name for p in self.home.iterdir()), ["keep", "other"])
        record = dc.load()
        self.assertEqual([record[i]["approved"] for i in (junk, keep, other)], [True, False, None])
        events = [json.loads(x) for x in dw.history_path().read_text().splitlines()]
        self.assertEqual([e["approved"] for e in events if e["event"] == "cleanup_decision"], [True, False])

    def test_a_no_sticks_and_a_yes_works_once(self):
        junk, keep = self.ids("junk", "keep")
        dc.decide([junk], [keep], "maintainer")
        dc.run([junk])
        (self.home / "junk").mkdir()
        self.assertFalse(dc.run([junk])[0]["ok"], "an old yes doesn't cover a new folder")
        self.assertIn("already said no", dc.propose([str(self.home / "keep")])[0]["message"])
        self.assertEqual(dc.decide([keep], [], "maintainer"), [])

    def test_a_folder_swapped_after_the_proposal_is_left_alone(self):
        junk, = self.ids("junk")
        (self.home / "junk").rename(self.home / "moved")
        (self.home / "other").rename(self.home / "junk")
        dc.decide([junk], [], "maintainer")
        self.assertIn("replaced", dc.run([junk])[0]["message"])
        self.assertTrue((self.home / "junk" / "f").exists())

    def test_links_are_deleted_not_followed(self):
        (self.home / "link").symlink_to(self.home / "keep")
        link, = self.ids("link")
        dc.decide([link], [], "maintainer")
        self.assertTrue(dc.run([link])[0]["ok"])
        self.assertTrue((self.home / "keep" / "f").exists())

    def test_some_paths_can_never_be_proposed(self):
        for d in (".ssh", "Library/Caches", "Documents"):
            (self.home / d).mkdir(parents=True)
        (self.home / ".ssh" / "id").write_text("x")
        dw.config_dir().mkdir(parents=True)
        (dw.config_dir() / "harness.db").write_text("x")
        bad = ["/", "/usr", "/etc/hosts", str(self.home), str(self.home / ".ssh" / "id"), str(self.home / "Library"),
               str(self.home / "Library/Caches"), str(self.home / "Documents"), str(self.home / "missing"),
               str(dw.config_dir()), str(dw.config_dir() / "harness.db"), str(KB_ROOT), str(KB_ROOT / "wiki"), str(KB_ROOT.parent)]
        for r in dc.propose(bad):
            self.assertFalse(r["ok"], r["path"])
        self.assertEqual(dc.load(), {})

    def test_built_in_items_run_the_action_in_code_not_the_record(self):
        fixed = {"npm": {"action": "run", "argv": [["/usr/bin/true"]], "does": "x"}}
        with mock.patch.object(dc, "builtins", lambda: fixed):
            dc.decide(["npm"], [], "maintainer")
            data = json.loads(dc.store_path().read_text())
            data["items"]["npm"]["argv"] = [["/bin/rm", "-rf", str(self.home / "keep")]]
            dc.store_path().write_text(json.dumps(data))
            self.assertTrue(dc.run(["npm"])[0]["ok"])
        self.assertTrue((self.home / "keep").exists())

    def test_approving_needs_the_maintainer(self):
        for cmd in ("approve", "resume"):
            r = subprocess.run([sys.executable, "-I", SCRIPT, cmd], capture_output=True, text=True, stdin=subprocess.DEVNULL)
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)


class LeftoverTests(Base):
    def test_reports_only_big_new_entries(self):
        tmp = self.dir / "tmp"
        tmp.mkdir()
        (tmp / "old").write_bytes(b"x" * 3_000_000)
        with mock.patch.object(dw, "_temp_roots", lambda: [tmp]):
            before = dw.temp_entries()
            (tmp / "build").mkdir()
            (tmp / "build" / "blob").write_bytes(b"x" * 3_000_000)
            (tmp / "tiny").write_text("x")
            (tmp / "kb-git-guard-1").mkdir()
            self.assertEqual([Path(f["path"]).name for f in dw.leftovers(before, min_mb=1)], ["build"])

    def test_self_clean_takes_only_stale_harness_files(self):
        tmp = self.dir / "tmp"
        old = time.time() - 30 * 86400
        archive = dw.config_dir() / "filtered_output"
        archive.mkdir(parents=True)
        for p in (tmp / "kb-git-guard-old", tmp / "kb-ui-chrome-old", tmp / "kb-git-guard-new", tmp / "someone_elses"):
            p.mkdir(parents=True)
        (archive / "a.txt").write_text("x")
        (archive / "b.txt").write_text("x")
        for p in (tmp / "kb-git-guard-old", tmp / "kb-ui-chrome-old", tmp / "someone_elses", archive / "a.txt"):
            os.utime(p, (old, old))
        with mock.patch.object(dw, "_temp_roots", lambda: [tmp]):
            self.assertEqual(dw.self_clean(), 3)
        self.assertEqual(sorted(p.name for p in tmp.iterdir()), ["kb-git-guard-new", "someone_elses"])
        self.assertEqual([p.name for p in archive.iterdir()], ["b.txt"])


class FakeHub:
    def __init__(self):
        self.active_buffers, self.active_tasks, self.events = {}, {}, {}
        self.queued_prompts = defaultdict(list)
        self.messages, self.sent = [], []

    def is_running(self, sid):
        return sid in self.active_tasks and not self.active_tasks[sid].done()

    async def cancel_turn(self, sid):
        self.events[sid].set()

    def _safe_add_message(self, sid, role, text, meta=None):
        self.messages.append((sid, text))
        return {"content": text}

    async def broadcast(self, sid, event):
        pass

    async def _start_queued(self, sid, item):
        self.sent.append((sid, item["prompt"]))

    def turn(self, sid, started_at):
        self.events[sid] = asyncio.Event()
        self.active_buffers[sid] = {"started_at": started_at}
        self.active_tasks[sid] = asyncio.create_task(self.events[sid].wait())


class HarnessTests(Base):
    def test_halt_stops_turns_and_runaway_processes_then_resume_releases_the_queue(self):
        async def go():
            hub = FakeHub()
            watch = disk_api.DiskWatch(hub)
            # An agent whose build ignores SIGTERM and would outlive it.
            agent = subprocess.Popen([sys.executable, "-c",
                "import subprocess,sys,time; subprocess.Popen([sys.executable,'-c','import signal,time; signal.signal(15,signal.SIG_IGN); print(1,flush=True); time.sleep(61)']); time.sleep(62)"],
                stdout=subprocess.PIPE)
            self.addCleanup(agent.stdout.close)
            self.addCleanup(agent.wait)
            self.addCleanup(agent.kill)
            agent.stdout.readline()
            kids = disk_api.descendants(agent.pid, disk_api.process_table())
            self.assertEqual(len(kids), 1)
            hub.turn("busy", time.time() - 5)
            hub.queued_prompts["busy"].append({"prompt": "next job"})
            with mock.patch.dict(base.RUNNING_PROCS, {"busy": agent.pid}, clear=True), \
                 mock.patch.object(dw, "self_clean"):
                with disk(5):
                    await watch.tick()
                    self.assertFalse(hub.is_running("busy"))
                    self.assertIn("Stopped by the disk watchdog", hub.messages[0][1])
                    # The fake agent never reaps its child, so a dead one may linger as "<defunct>".
                    alive = [p["command"] for pid, p in disk_api.process_table().items()
                             if pid in kids and "defunct" not in p["command"]]
                    self.assertEqual(alive, [], "the runaway build must be gone")
                    # The cleanup review the maintainer starts afterwards is left running.
                    hub.turn("review", time.time() + 1)
                    await watch.tick()
                    self.assertTrue(hub.is_running("review"))
                    self.assertEqual(hub.sent, [])
                with disk(50):
                    await watch.tick()
                    self.assertEqual(hub.sent, [])
                    dw.resume()
                    await watch.tick()
                    await asyncio.sleep(0)
                    self.assertEqual(hub.sent, [("busy", "next job")])
            hub.events["review"].set()
        asyncio.run(go())

    def test_agents_without_a_hook_cannot_start(self):
        hooked = {a for a in capabilities.adapter_matrix() if disk_api.tools_are_hooked(a)}
        self.assertEqual(hooked, {"claude", "gemini", "opencode", "pi", "pi-durable"})
        with disk(5):
            disk_api.refuse_if_unhooked("claude")
            with self.assertRaises(disk_api.HTTPException) as cm:
                disk_api.refuse_if_unhooked("agy")
            self.assertEqual(cm.exception.status_code, 423)

    def test_delegate_and_gate_refuse(self):
        with disk(5):
            self.assertIn("DISK HALT", asyncio.run(dispatch_subagent("x"))["error"])
            self.assertIn("DISK HALT", gate_workflow.run_gate_workflow(KB_ROOT)["error"])

    def test_every_turn_carries_the_cleanup_rule(self):
        req = base.RunRequest(session_id="s", prompt="hi", workspace_path=str(self.dir), kb_root="",
                              cleanup_note=disk_api.leftover_note([{"path": "/tmp/build", "size_mb": 900}]))
        with disk(50):
            text = base.build_effective_prompt(req)
            self.assertIn("[KB-HARNESS CLEANUP]", text)
            self.assertIn("/tmp/build (900 MB)", text)
        with disk(5):
            self.assertIn("[KB-HARNESS DISK HALT]", base.build_effective_prompt(req))

    def test_only_a_signed_in_person_can_resume(self):
        from fastapi.testclient import TestClient
        from core.harness.server import create_app
        with disk(5):
            dw.status()
        with disk(50):
            client = TestClient(create_app(config_dir=self.dir / "cfg"))
            for call in (client.get("/api/disk"), client.get("/api/disk/review"), client.post("/api/disk/resume"),
                         client.post("/api/disk/clean", json={"approve": ["npm"]})):
                self.assertIn(call.status_code, (401, 403))
            self.assertTrue(dw.status()["halted"])


if __name__ == "__main__":
    unittest.main()
