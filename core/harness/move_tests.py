"""Packing one invented home folder and restoring it into another."""
from __future__ import annotations

import contextlib
import io
import json
import os
import sqlite3
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core.harness import move


class MoveTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="kb-move-test-")
        self.addCleanup(tmp.cleanup)
        roomy = mock.patch.object(move.shutil, "disk_usage", return_value=mock.Mock(free=10**12))  # /tmp may be small
        roomy.start()
        self.addCleanup(roomy.stop)
        self.top = Path(tmp.name).resolve()
        self.old, self.new = self.top / "Users" / "ann", self.top / "home" / "bo"
        self.new.mkdir(parents=True)
        self.kb = self.old / "notes" / "kb"
        self.write("notes/kb/core/state.md", "| Key | Value |\n|---|---|\n| app_workspace | `~/apps` |\n")
        self.write("notes/kb/skills/projects/SKILL.md", "| Project | Path | What |\n|---|---|---|\n| [x](x.md) | `~/site` | A site |\n")
        self.write("notes/kb/_site/index.html", "built")
        self.write("notes/kb/.git/HEAD", "ref: refs/heads/main")
        self.write("apps/shop/.env", "KEY=1")
        self.write("apps/shop/run.sh", "echo hi").chmod(0o755)
        self.write("apps/shop/.venv/pyvenv.cfg", "")
        self.write("apps/shop/.venv/lib/big.py", "")
        self.write("apps/shop/node_modules/x/index.js", "")
        self.write("apps/big/data.bin", "x")
        (self.old / "apps/shop/latest").symlink_to(self.old / "apps/shop/run.sh")
        self.write("site/index.html", "hello")
        self.write("other/readme", "elsewhere")
        self.write(".ssh/id", "never")
        self.write(".config/kb-harness/config.json", json.dumps({
            "kb_root": str(self.kb), "workspaces": [{"id": "kb", "path": str(self.kb)}], "adapters": {"binary_overrides": {"claude": "/nowhere/claude", "sh": "/bin/sh"}}}))
        self.write(".config/kb-harness/logs/a.log", "noise")
        self.write(".config/kb-harness/server.pid", "1")
        self.write(".claude/settings.json", json.dumps({"hook": f"python3 {self.kb}/x.py", "near": f"{self.old}a/x"}))
        (self.old / ".claude/skills").mkdir()
        self.write(".gemini/config/hooks.json", "{}")
        (self.old / ".gemini/config/skills").mkdir()
        (self.old / ".gemini/config/skills/kb").symlink_to(self.kb / "core")
        for name, text in ((str(self.kb), f'{{"cwd":"{self.kb}"}}\n'), (f"{self.kb}/core", "sub"), (str(self.old / "other"), "not ours")):
            chat = self.write(f"{move.CHATS}/{move.chat_name(name)}/a.jsonl", text)
            os.utime(chat, (1000, 1000))
        self.db = sqlite3.connect(self.old / ".config/kb-harness/harness.db")
        self.addCleanup(self.db.close)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("CREATE TABLE sessions (backend_session_id TEXT)")
        self.db.execute("INSERT INTO sessions VALUES (?)", (f"{self.old}/.config/kb-harness/pi/s.jsonl",))
        self.db.commit()  # still in the -wal file, as with a running harness

    def write(self, rel: str, text: str, home: Path | None = None) -> Path:
        p = (home or self.old) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p

    def moved(self, skip: list[str] | None = None, also: list[str] | None = None) -> Path:
        out = self.top / "kb-move.tar.gz"
        done = move.pack(self.old, self.kb, out, skip or [], also or [])
        self.assertEqual(done["not_read"], [])
        self.assertEqual(out.stat().st_mode & 0o777, 0o600)
        with tarfile.open(out) as tar:
            self.names = {n.removeprefix("kb-move/home/") for n in tar.getnames()}
            tar.extractall(self.new, filter="tar")
        self.restore()
        return self.new

    def restore(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(move.restore(self.new / "kb-move", self.new), self.new / "notes/kb")

    def test_a_new_terminal_finds_the_programs(self) -> None:
        with mock.patch.dict(os.environ, {"HOME": str(self.new), "SHELL": "/bin/bash"}):
            for _ in range(2):  # the second time there is nothing left to do
                setup = move.Setup(self.new, self.kb)
                setup.on_path()
            seen = subprocess.run(["/bin/bash", "-ic", "echo $PATH"], capture_output=True, text=True, check=False,
                                  stdin=subprocess.DEVNULL, env={"HOME": str(self.new), "PATH": "/usr/bin:/bin"}).stdout
        self.assertEqual(setup.todo, [])
        self.assertIn(str(self.new / ".local/bin"), seen)
        self.assertEqual((self.new / ".bashrc").read_text().count(".local/bin"), 1)

    def test_everything_arrives_and_points_at_the_new_home(self) -> None:
        new = self.moved()
        self.assertEqual((new / "apps/shop/.env").read_text(), "KEY=1")
        self.assertTrue(os.access(new / "apps/shop/run.sh", os.X_OK))
        self.assertEqual(os.readlink(new / "apps/shop/latest"), str(new / "apps/shop/run.sh"))
        self.assertEqual((new / "site/index.html").read_text(), "hello")
        self.assertTrue((new / "notes/kb/.git/HEAD").is_file())
        config = json.loads((new / ".config/kb-harness/config.json").read_text())
        self.assertEqual((config["kb_root"], config["workspaces"][0]["path"]), (str(new / "notes/kb"),) * 2)
        self.assertEqual(config["adapters"]["binary_overrides"], {"sh": "/bin/sh"})
        settings = json.loads((new / ".claude/settings.json").read_text())
        self.assertEqual(settings, {"hook": f"python3 {new}/notes/kb/x.py", "near": f"{self.old}a/x"})
        with contextlib.closing(sqlite3.connect(new / ".config/kb-harness/harness.db")) as db:
            self.assertEqual(db.execute("SELECT * FROM sessions").fetchall(), [(f"{new}/.config/kb-harness/pi/s.jsonl",)])

    def test_chats_are_found_again_under_the_new_path_and_keep_their_time(self) -> None:
        new = self.moved()
        chats = {p.name for p in (new / move.CHATS).iterdir()}
        self.assertEqual(chats, {move.chat_name(f"{new}/notes/kb"), move.chat_name(f"{new}/notes/kb/core")})
        chat = new / move.CHATS / move.chat_name(f"{new}/notes/kb") / "a.jsonl"
        self.assertEqual((chat.read_text(), chat.stat().st_mtime), (f'{{"cwd":"{new}/notes/kb"}}\n', 1000))

    def test_what_a_machine_makes_itself_and_other_secrets_stay(self) -> None:
        self.moved()
        for part in ("node_modules", ".venv", "_site", "logs", "server.pid", ".ssh", "-wal", "other", "config/skills/kb"):
            self.assertFalse([n for n in self.names if part in n], part)

    def test_it_refuses_to_fill_the_disk(self) -> None:
        with mock.patch.object(move.shutil, "disk_usage", return_value=mock.Mock(free=10**10)), self.assertRaises(SystemExit):
            self.moved()
        self.assertEqual(list(self.top.glob("*.tar.gz*")), [])

    def test_leaving_out_and_adding(self) -> None:
        new = self.moved(skip=["~/apps/big"], also=["~/other"])
        self.assertFalse((new / "apps/big").exists())
        self.assertEqual((new / "other/readme").read_text(), "elsewhere")
        self.assertTrue((new / move.CHATS / move.chat_name(f"{new}/other") / "a.jsonl").exists())

    def test_nothing_already_there_is_lost_and_a_second_run_changes_nothing(self) -> None:
        self.write(".claude/settings.json", "mine", self.new)
        self.write(".claude/settings.json.before-move", "older", self.new)
        self.write("site/index.html", "mine", self.new)
        new = self.moved()
        self.assertEqual((new / ".claude/settings.json.before-move-2").read_text(), "mine")
        self.assertEqual((new / ".claude/settings.json.before-move").read_text(), "older")
        self.assertEqual((new / "site.before-move/index.html").read_text(), "mine")
        before = sorted(str(p) for p in new.rglob("*"))
        self.restore()
        self.assertEqual(sorted(str(p) for p in new.rglob("*")), before)

    def test_the_restore_script_is_valid(self) -> None:
        self.moved()
        script = self.new / "kb-move/restore"
        self.assertTrue(os.access(script, os.X_OK))
        self.assertNotIn("@PAIRS@", script.read_text())
        self.assertEqual(subprocess.run(["bash", "-n", str(script)], check=False).returncode, 0)


if __name__ == "__main__":
    unittest.main()
