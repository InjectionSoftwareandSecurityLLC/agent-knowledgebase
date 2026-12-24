#!/usr/bin/env python3
"""Unit & integration tests for tool-output filtering, zero-token compaction,
FTS5 session recall, and cross-CLI historical import."""
from __future__ import annotations

import json
import os
import sqlite3
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core.harness.capabilities import verify_parity
from core.harness.chat_import import import_all_sessions, runs_by_itself
from core.harness.compaction import (
    build_continuity_context,
    should_auto_compact,
    soft_compact_session,
    summarize_messages,
)
from core.harness.store import SessionStore
from core.harness.tool_filter import classify_command, classify_shell_line, filter_output, filter_stats


class ToolFilterTests(unittest.TestCase):
    def test_classify_allowlist_and_skips(self):
        self.assertEqual(classify_command("git", ["status"]), "git_status")
        self.assertIsNone(classify_command("git", ["status", "--porcelain"]))
        self.assertIsNone(classify_command("git", ["status", "-s"]))
        self.assertEqual(classify_command("git", ["-C", "/tmp", "log"]), "git_log")
        self.assertEqual(classify_command("git", ["diff"]), "git_diff")
        self.assertIsNone(classify_command("git", ["diff", "--stat"]))
        self.assertIsNone(classify_command("git", ["commit", "-m", "hi"]))
        self.assertEqual(classify_command("ls", ["-laR"]), "ls_recursive")
        self.assertIsNone(classify_command("ls", ["-la"]))
        self.assertEqual(classify_command("pytest", ["-q"]), "pytest")
        self.assertEqual(classify_command("python3", ["-m", "unittest"]), "unittest")
        self.assertEqual(classify_command("npm", ["install"]), "npm_install")
        self.assertEqual(classify_shell_line("cd repo && pytest -v"), "pytest")

    def test_small_output_and_disable_env(self):
        with tempfile.TemporaryDirectory() as td:
            env = {"KB_TOOL_FILTER": "1", "KB_TOOL_FILTER_DIR": td}
            small = "line\n" * 10
            out, filtered, saved = filter_output("git_diff", small, env=env)
            self.assertFalse(filtered)
            self.assertIsNone(saved)
            self.assertEqual(out, small)

            big = "diff --git a/a.py b/a.py\n" + ("+added line\n" * 100)
            out2, filtered2, saved2 = filter_output("git_diff", big, env={"KB_TOOL_FILTER": "0", "KB_TOOL_FILTER_DIR": td})
            self.assertFalse(filtered2)
            self.assertEqual(out2, big)

    def test_large_diff_filtered_privately_and_stats(self):
        with tempfile.TemporaryDirectory() as td:
            env = {"KB_TOOL_FILTER": "1", "KB_TOOL_FILTER_DIR": td}
            big = "diff --git a/foo.py b/foo.py\n@@ -1,3 +1,80 @@\n" + ("+print('hello world')\n" * 80)
            out, filtered, saved = filter_output("git_diff", big, env=env)
            self.assertTrue(filtered)
            self.assertIsNotNone(saved)
            self.assertLess(len(out), len(big))
            self.assertIn("foo.py", out)
            self.assertIn(saved, out)
            p = Path(saved)
            self.assertTrue(p.is_file())
            self.assertEqual(p.read_text(encoding="utf-8"), big)
            mode = stat.S_IMODE(p.stat().st_mode)
            self.assertEqual(mode, 0o600)

            st = filter_stats(env=env)
            self.assertEqual(st["events"], 1)
            self.assertGreater(st["saved_chars"], 0)

    def test_hook_cli_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            env = dict(os.environ, KB_TOOL_FILTER="1", KB_TOOL_FILTER_DIR=td)
            big = "\n".join(f"test_{i} PASSED" for i in range(120)) + "\n120 passed in 2.1s\n"
            payload = json.dumps({"command": "pytest -v", "output": big})
            r = subprocess.run(
                [sys.executable, "-I", str(REPO_ROOT / "core/harness/tool_filter.py"), "hook"],
                input=payload,
                text=True,
                capture_output=True,
                env=env,
                check=True,
            )
            data = json.loads(r.stdout)
            self.assertTrue(data["filtered"])
            self.assertEqual(data["kind"], "pytest")
            self.assertLess(len(data["output"]), len(big))


class FilterReaderTests(unittest.TestCase):
    """Run as an agent does: a shell whose output is captured, with the shim in front of git."""

    def _agent_runs(self, line: str, capture: str = "pipe") -> tuple[str, Path]:
        td = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, td, True)
        (td / "real").write_text('#!/bin/sh\necho "diff --git a/a.py b/a.py"; i=0; while [ $i -lt 300 ]; do echo "+line $i"; i=$((i+1)); done\n')
        (td / "git").write_text(f'#!/bin/sh\nexec "{sys.executable}" -I "{REPO_ROOT}/core/harness/tool_filter.py" shell git "{td}/real" "$@"\n')
        for f in ("real", "git"):
            (td / f).chmod(0o755)
        env = dict(os.environ, KB_TOOL_FILTER="1", KB_TOOL_FILTER_DIR=str(td / "full"), PATH=f"{td}:{os.environ['PATH']}",
                   KB_HARNESS_PID=str(os.getppid()))  # this test is the agent, whatever started it the harness
        with (td / "captured").open("w") as fh:
            to = {"stdout": fh, "stderr": fh} if capture == "file" else {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE}
            r = subprocess.run(["bash", "-c", line], cwd=td, env=env, text=True, timeout=60, **to)
        return (td / "captured").read_text() if capture == "file" else r.stdout, td

    def test_what_the_agent_reads_is_shortened(self):
        for capture in ("pipe", "file"):
            for line in ("git diff", "cd . && git diff; true", "bash -c 'git diff; true'", "(git diff; true)"):
                if (line, capture) == ("git diff", "file"):
                    continue  # no shell is left to tell this from `git diff > x`, so it stays whole
                out, _ = self._agent_runs(line, capture)
                self.assertTrue("[kb-tool-filter" in out, (line, capture))

    def test_saved_and_piped_output_is_whole(self):
        for capture in ("pipe", "file"):
            for line in ("git diff > x", "git diff > x 2>&1", "git diff | cat > x", "(git diff; true) | cat > x",
                         'v=$(git diff); echo "$v" > x', f"{sys.executable} -c \"import subprocess; open('x','wb').write(subprocess.check_output(['git','diff']))\""):
                _, td = self._agent_runs(line, capture)
                saved = (td / "x").read_text()
                self.assertEqual((saved.count("\n"), "kb-tool-filter" in saved), (301, False), (line, capture))


class CompactionTests(unittest.TestCase):
    def test_deterministic_summary_and_continuity_budget(self):
        msgs = []
        for i in range(20):
            msgs.append({
                "id": i * 2 + 1,
                "role": "user",
                "content": f"## Step {i}\nPlease update core/harness/server.py for item {i}. " + ("x" * 1200),
            })
            msgs.append({
                "id": i * 2 + 2,
                "role": "assistant",
                "content": f"Outcome: Finished step {i} in core/harness/store.py.\n" + ("y" * 1200),
            })

        summary = summarize_messages(msgs[:20], max_chars=3000)
        self.assertIn("Compacted Session Summary", summary)
        self.assertIn("core/harness/server.py", summary)
        self.assertIn("Outcome:", summary)
        self.assertLessEqual(len(summary), 3000)

        ctx = build_continuity_context(msgs, char_budget=12000, msg_cap=1500)
        self.assertIn("[PRIOR CONVERSATION CONTEXT]", ctx)
        self.assertIn("[END CONTEXT — CONTINUE FROM HERE]", ctx)
        self.assertIn("Compacted Session Summary", ctx)
        self.assertLessEqual(len(ctx), 13000)

    def test_soft_compaction_keeps_originals_lossless(self):
        with tempfile.TemporaryDirectory() as td:
            store = SessionStore(Path(td) / "harness.db")
            sess = store.create_session("Compact Test", "kb", "claude", "sonnet")
            sid = sess["id"]
            for i in range(12):
                store.add_message(sid, "user" if i % 2 == 0 else "assistant", f"Message {i} about core/harness/store.py")

            self.assertFalse(should_auto_compact(store.list_messages(sid), msg_threshold=40, char_threshold=60000))
            self.assertTrue(should_auto_compact(store.list_messages(sid), msg_threshold=10, char_threshold=60000))

            res = soft_compact_session(store, sid, keep_recent=4)
            self.assertEqual(res["compacted"], 8)

            active = store.list_messages(sid, include_compacted=False)
            self.assertEqual(len(active), 5)  # 1 summary + 4 recent
            self.assertTrue((active[0].get("meta") or {}).get("compacted_summary"))
            self.assertIn("Message 8", active[1]["content"])

            # Originals remain in DB for export, fork, and FTS5 recall!
            all_msgs = store.list_messages(sid, include_compacted=True)
            originals = [m for m in all_msgs if not (m.get("meta") or {}).get("compacted_summary")]
            self.assertEqual(len(originals), 12)
            md = store.export_session_markdown(sid)
            self.assertIn("Message 0", md)
            self.assertIn("Message 11", md)
            hits = store.search_messages("Message 0")
            self.assertEqual(len(hits), 1)


class RecallAndImportTests(unittest.TestCase):
    def test_fts5_search_reindex_and_cleanup(self):
        with tempfile.TemporaryDirectory() as td:
            store = SessionStore(Path(td) / "harness.db")
            s1 = store.create_session("Alpha Chat", "kb", "claude", "sonnet")
            m1 = store.add_message(s1["id"], "user", "Let us configure Tailscale Serve with FTS5 indexing.")
            store.add_message(s1["id"], "assistant", "Done, Tailscale Serve is configured.")

            hits = store.search_messages("Tailscale FTS5")
            self.assertEqual(len(hits), 1)
            self.assertEqual(hits[0]["message_id"], m1["id"])
            self.assertIn("«", hits[0]["snippet"])

            rb = store.rebuild_fts()
            self.assertEqual(rb["indexed"], 2)

            # Default delete is soft-archive: hides from active list, keeps in FTS5 recall
            self.assertTrue(store.delete_session(s1["id"]))
            self.assertEqual(store.list_sessions(), [])
            self.assertEqual(len(store.list_sessions(include_archived=True)), 1)
            archived_hits = store.search_messages("Tailscale")
            self.assertEqual(len(archived_hits), 2)
            self.assertTrue(archived_hits[0]["archived"])

            # Unarchive restores to active list
            store.unarchive_session(s1["id"])
            self.assertEqual(len(store.list_sessions()), 1)

            # Explicit permanent delete purges session, messages, and FTS5 rows
            self.assertTrue(store.delete_session(s1["id"], permanent=True))
            self.assertIsNone(store.get_session(s1["id"]))
            self.assertEqual(store.search_messages("Tailscale"), [])

    def test_import_all_six_sources_and_idempotency(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            store = SessionStore(root / "harness.db")

            # 1. Claude main + subagent
            c_proj = root / "claude/projA"
            (c_proj / "s1/subagents").mkdir(parents=True)
            (c_proj / "main1.jsonl").write_text(
                json.dumps({"type": "user", "timestamp": "2026-12-01T10:00:00Z", "cwd": "/x/my_kb",
                            "message": {"role": "user", "content": "Build the assistant voice bridge"}}) + "\n" +
                json.dumps({"type": "assistant", "timestamp": "2026-12-01T10:01:00Z",
                            "message": {"role": "assistant", "model": "claude-sonnet", "content": [{"type": "text", "text": "Voice bridge ready."}]}}) + "\n",
                encoding="utf-8",
            )
            (c_proj / "s1/subagents/sub1.jsonl").write_text(
                json.dumps({"type": "user", "timestamp": "2026-12-01T10:02:00Z",
                            "message": {"role": "user", "content": "Subagent lookup for ExampleApp"}}) + "\n",
                encoding="utf-8",
            )

            # 2. OpenCode SQLite
            oc_db = root / "opencode.db"
            con = sqlite3.connect(str(oc_db))
            con.executescript("""
                CREATE TABLE session (id TEXT, title TEXT, directory TEXT, model TEXT, time_created INTEGER, time_updated INTEGER);
                CREATE TABLE message (id TEXT, session_id TEXT, time_created INTEGER, data TEXT);
                CREATE TABLE part (id TEXT, message_id TEXT, session_id TEXT, time_created INTEGER, data TEXT);
            """)
            con.execute("INSERT INTO session VALUES ('oc1', 'OpenCode Chat', '/kb', 'big-pickle', 1796000000000, 1796000060000)")
            con.execute("INSERT INTO message VALUES ('m1', 'oc1', 1796000000000, ?)", (json.dumps({"role": "user"}),))
            con.execute("INSERT INTO part VALUES ('p1', 'm1', 'oc1', 1796000000000, ?)", (json.dumps({"type": "text", "text": "OpenCode quota probe"}),))
            con.commit()
            con.close()

            # 3 & 4. AGY Desktop + AGY CLI
            for folder in ("agy", "agy_cli"):
                tx = root / folder / "conv1/.system_generated/logs/transcript.jsonl"
                tx.parent.mkdir(parents=True)
                tx.write_text(
                    json.dumps({"type": "USER_INPUT", "created_at": "2026-12-02T00:00:00Z", "content": f"Question in {folder}"}) + "\n" +
                    json.dumps({"type": "PLANNER_RESPONSE", "created_at": "2026-12-02T00:01:00Z", "model": "gemini-4", "content": f"Answer in {folder}"}) + "\n",
                    encoding="utf-8",
                )

            # 5. Gemini CLI
            g_chat = root / "gemini_tmp/proj/chats/chat1.json"
            g_chat.parent.mkdir(parents=True)
            g_chat.write_text(json.dumps({
                "sessionId": "g1",
                "messages": [{"type": "user", "content": "Gemini CLI session check", "timestamp": "2026-12-03T00:00:00Z"}],
            }), encoding="utf-8")

            # 6. Pi
            pi_file = root / "pi/sess1.jsonl"
            pi_file.parent.mkdir(parents=True)
            pi_file.write_text(
                json.dumps({"type": "session", "id": "pi1", "timestamp": "2026-12-04T00:00:00Z", "cwd": "/kb"}) + "\n" +
                json.dumps({"type": "message", "timestamp": "2026-12-04T00:01:00Z",
                            "message": {"role": "user", "content": [{"type": "text", "text": "Pi package native tools"}]}}) + "\n",
                encoding="utf-8",
            )

            # 7. Voice Assistant (General/Command exchanges; 'chat' route skipped to avoid duplicates)
            voice_file = root / "voice_history.json"
            voice_file.write_text(json.dumps({
                "exchanges": [
                    {"id": "v1", "t": 1734000000, "route": "general", "you": "Remember our Tailscale port is 8787", "hermes": "Noted — Harness binds 8787 behind Tailscale Serve."},
                    {"id": "v2", "t": 1734000060, "route": "chat", "you": "already in native chat", "hermes": "skipped here"},
                ]
            }), encoding="utf-8")

            src_paths = {
                "claude": root / "claude",
                "opencode": oc_db,
                "agy": root / "agy",
                "agy-cli": root / "agy_cli",
                "gemini": root / "gemini_tmp",
                "pi": root / "pi",
                "voice": voice_file,
            }

            r1 = import_all_sessions(store, include_subagents=True, source_paths=src_paths)
            self.assertEqual(r1["totals"]["inserted"], 8)
            self.assertEqual(r1["totals"]["messages"], 12)

            # Second run must be 100% idempotent
            r2 = import_all_sessions(store, include_subagents=True, source_paths=src_paths)
            self.assertEqual(r2["totals"]["inserted"], 0)
            self.assertEqual(r2["totals"]["unchanged"], 8)

            # Active list stays uncluttered; FTS5 search finds all imported sources including voice
            self.assertEqual(len(store.list_sessions(include_imported=False)), 0)
            self.assertEqual(len(store.list_sessions(include_imported=True)), 8)
            self.assertEqual(len(store.search_messages("ExampleApp")), 1)
            self.assertEqual(len(store.search_messages("OpenCode quota")), 1)
            self.assertEqual(len(store.search_messages("Pi package")), 1)
            self.assertEqual(len(store.search_messages("Tailscale port")), 1)
            self.assertEqual(len(store.search_messages("already in native chat")), 0)

    def test_voice_record_outlives_the_trimmed_history(self):
        """Each sync used to replace the stored voice chat with the last 50 exchanges, so older ones
        were lost. The database keeps every exchange, in order, whatever the file drops."""
        from core.harness.livekit_agent import history
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            store = SessionStore(root / "harness.db")
            voice = root / "voice_history.json"
            none = root / "none"
            paths = {k: none for k in ("claude", "opencode", "agy", "agy-cli", "gemini", "pi")} | {"voice": voice}

            def sync():
                return import_all_sessions(store, sources=["voice"], source_paths=paths)["by_source"]["voice"]

            os.environ["KB_VOICE_HISTORY"] = str(voice)
            try:
                long_idea = "Idea one: a heads-up display. " + "detail " * 1000
                history.record("t0", long_idea, "Cataloged.", "general")
                sync()
                for n in range(1, history.MAX_EXCHANGES + 31):
                    history.record(f"t{n}", f"question {n}", "", "general")
                    sync()  # the answer can arrive after the first sync
                    history.record(f"t{n}", f"question {n}", f"answer {n}", "general")
                    sync()
                self.assertEqual(len(history.load()), history.MAX_EXCHANGES)
                self.assertEqual(sync()["unchanged"], 1)
                sid = store.list_sessions(include_imported=True)[0]["id"]
                want = [long_idea.strip(), "Cataloged."]
                for n in range(1, history.MAX_EXCHANGES + 31):
                    want += [f"question {n}", f"answer {n}"]
                self.assertEqual([m["content"] for m in store.list_messages(sid)], want)
                self.assertEqual(len(store.search_messages("heads-up display")), 1)

                # An answer that goes on is updated in place, in the search index too.
                history.record("t80", "question 80", "answer 80 with zebra", "general")
                self.assertEqual(sync()["updated"], 1)
                self.assertEqual(store.list_messages(sid)[-1]["content"], "answer 80 with zebra")
                self.assertEqual(len(store.search_messages("zebra")), 1)

                # Starting fresh empties the working copy, not the record.
                history.clear()
                history.record("new", "hello again", "hi", "general")
                sync()
                self.assertEqual([m["content"] for m in store.list_messages(sid)][-3:], ["answer 80 with zebra", "hello again", "hi"])
                self.assertEqual(len(store.list_messages(sid)), len(want) + 2)
                self.assertLessEqual(max(len(t) for _r, t in history.context()), history.CONTEXT_TEXT)
            finally:
                os.environ.pop("KB_VOICE_HISTORY", None)

    def test_reimport_adds_and_never_deletes(self):
        with tempfile.TemporaryDirectory() as td:
            store = SessionStore(Path(td) / "harness.db")

            def put(*msgs, updated="2026-12-24T00:00:00Z"):
                return store.upsert_imported_session(
                    source="claude", external_id="p/s", title="T", adapter="claude", model="m", workspace_id="kb",
                    created_at="2026-12-23T00:00:00Z", updated_at=updated,
                    messages=[{"role": r, "content": c, "created_at": t} for r, c, t in msgs])

            a, b = ("user", "yes", "1"), ("assistant", "Working", "2")
            first = put(a, b, ("user", "yes", "3"))
            self.assertEqual((first["action"], first["messages"]), ("inserted", 3))  # the same words twice are two messages
            self.assertEqual(put(a, b, ("user", "yes", "3"))["action"], "unchanged")
            grown = put(a, ("assistant", "Working on it, done.", "2"), ("user", "yes", "3"), ("assistant", "Bye", "4"))
            self.assertEqual((grown["action"], grown["messages"]), ("updated", 4))
            put(("assistant", "Bye", "4"))  # the source lost its older messages
            self.assertEqual([m["content"] for m in store.list_messages(first["session_id"])],
                             ["yes", "Working on it, done.", "yes", "Bye"])

    def test_forget_erases_one_conversation_for_good(self):
        from core.harness import forget
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            store = SessionStore(root / "harness.db")
            voice = root / "voice_history.json"
            day = 1_798_000_000
            said = [("a1", day, "my zebra secret"), ("a2", day + 60, "more about it"), ("b1", day + 90_000, "the weather")]
            voice.write_text(json.dumps({"exchanges": [
                {"id": i, "t": t, "route": "general", "you": y, "hermes": f"reply {i}"} for i, t, y in said]}), encoding="utf-8")
            proj = root / "claude/p"
            (proj / "run1/subagents").mkdir(parents=True)
            for name, text in (("term1", "terminal walrus"), ("run1", "native walrus"), ("run1/subagents/agent-1", "sub walrus")):
                (proj / f"{name}.jsonl").write_text(json.dumps({"type": "user", "timestamp": "2026-12-01T10:00:00Z", "cwd": "/work/p",
                                                    "message": {"role": "user", "content": text}}) + "\n", encoding="utf-8")

            def sync():
                return import_all_sessions(store, sources=["voice", "claude"], skip_ids=store.harness_run_ids(),
                                           source_paths={"voice": voice, "claude": root / "claude"})

            native = store.create_session(title="native", workspace_id="kb", adapter="claude", model="m", mode="plan")
            store.update_session(native["id"], backend_session_id="run1")
            store.add_message(native["id"], "user", "native walrus")
            sync()
            os.environ["KB_VOICE_HISTORY"] = str(voice)
            try:
                found = forget.find(store, "zebra")
                self.assertEqual([(f["source"], f["messages"]) for f in found], [("voice", 4)])  # not the next day's
                ref = found[0]["ref"]
                self.assertFalse(forget.remove(store, [ref])["removed"])
                self.assertEqual(len(store.search_messages("zebra")), 1)
                self.assertFalse(forget.remove(store, [ref.split(":")[0]], yes=True)["ok"])  # never the whole voice chat
                self.assertFalse(forget.remove(store, ["nonsense"], yes=True)["ok"])

                out = forget.remove(store, [ref], yes=True)
                self.assertTrue(out["removed"] and out["scrubbed"])
                self.assertNotIn("zebra", voice.read_text())
                self.assertIn("the weather", voice.read_text())
                for f in root.glob("harness.db*"):
                    self.assertNotIn(b"zebra", f.read_bytes(), f.name)

                self.assertEqual(len(forget.find(store, "walrus")), 3)
                self.assertEqual(forget.remove(store, [native["id"]])["conversations"][0]["subagents"], 1)
                self.assertTrue(forget.remove(store, [native["id"]], yes=True)["kept"])
                left = forget.find(store, "walrus")
                self.assertEqual([f["title"] for f in left], ["terminal walrus"])  # its subagent went with it
                self.assertTrue(forget.remove(store, [left[0]["ref"]], yes=True)["kept"])
                voice.write_text(json.dumps({"exchanges": [
                    {"id": i, "t": t, "route": "general", "you": y, "hermes": f"reply {i}"} for i, t, y in said]}), encoding="utf-8")
                sync()  # even from a source that still has it, nothing comes back
                self.assertEqual(store.search_messages("zebra"), [])
                self.assertEqual([h["session_title"] for h in store.search_messages("walrus")], [])
                self.assertEqual(len(store.search_messages("weather")), 1)
            finally:
                os.environ.pop("KB_VOICE_HISTORY", None)

    def test_background_import_reads_only_what_it_should(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            store = SessionStore(root / "harness.db")
            proj = root / "claude/proj"
            proj.mkdir(parents=True)

            def chat(name, cwd, age=0):
                f = proj / f"{name}.jsonl"
                f.write_text(json.dumps({"type": "user", "timestamp": "2026-12-01T10:00:00Z", "cwd": cwd,
                                         "message": {"role": "user", "content": f"hello from {name}"}}) + "\n", encoding="utf-8")
                os.utime(f, (time.time() - age,) * 2)

            chat("terminal", "/work/project")
            chat("ownrun", "/work/project")
            chat("testrun", str(root / "ws"))
            chat("old", "/work/project", age=9000)
            native = store.create_session(title="native", workspace_id="kb", adapter="claude", model="m", mode="plan")
            store.update_session(native["id"], backend_session_id="ownrun")
            self.assertEqual(store.harness_run_ids(), {"ownrun"})
            res = import_all_sessions(store, sources=["claude"], source_paths={"claude": root / "claude"},
                                      since=time.time() - 3600, skip_ids=store.harness_run_ids(), skip_scratch=True)
            self.assertEqual(res["totals"]["inserted"], 1)
            self.assertEqual(len(store.search_messages("terminal")), 1)

            home = Path.home() / ".config" / "kb-harness"
            self.assertTrue(runs_by_itself(home, {}))
            self.assertFalse(runs_by_itself(root, {}))  # a test server's throwaway folder
            self.assertTrue(runs_by_itself(root, {"import_chats": True}))  # Docker, or a folder of your own
            self.assertFalse(runs_by_itself(home, {"import_chats": False}))

    def test_capability_parity_includes_phase4(self):
        p = verify_parity(REPO_ROOT)
        self.assertTrue(p["ok"], msg=f"Parity failed: {p}")
        for cap in ("tool_filter", "compaction", "past_chat_recall"):
            self.assertIn(cap, p["capabilities"])


if __name__ == "__main__":
    unittest.main()
