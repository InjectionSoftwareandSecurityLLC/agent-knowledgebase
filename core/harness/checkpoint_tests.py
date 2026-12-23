"""Pre-turn checkpoints: same snapshot as a full scan, and never the reason a chat turn fails.

    .venv/bin/python -m unittest core.harness.checkpoint_tests
"""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core.harness import checkpoints


def git(cwd, *args, **env):
    r = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                       cwd=cwd, capture_output=True, text=True, env=dict(os.environ, **env))
    if r.returncode:
        raise AssertionError(r.stderr)
    return r.stdout.strip()


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name) / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q")
        for name in ("kept", "edited", "removed", "staged"):
            (self.repo / name).write_text(name)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "first")
        (self.repo / "edited").write_text("new text")
        (self.repo / "removed").unlink()
        (self.repo / "added").write_text("added")
        (self.repo / "staged").write_text("staged, then edited again")
        git(self.repo, "add", "staged")
        (self.repo / "staged").write_text("latest")

    def full_scan(self):
        idx = str(self.repo.parent / "scan-index")
        git(self.repo, "read-tree", "HEAD", GIT_INDEX_FILE=idx)
        git(self.repo, "add", "-A", GIT_INDEX_FILE=idx)
        return git(self.repo, "write-tree", GIT_INDEX_FILE=idx)

    def test_matches_a_full_scan_and_leaves_the_index_alone(self):
        before = git(self.repo, "status", "--porcelain")
        self.assertEqual(checkpoints.create_checkpoint(str(self.repo))["tree_sha"], self.full_scan())
        self.assertEqual(git(self.repo, "status", "--porcelain"), before)

    def test_works_without_an_index(self):
        (self.repo / ".git" / "index").unlink()
        self.assertEqual(checkpoints.create_checkpoint(str(self.repo))["tree_sha"], self.full_scan())

    def test_works_in_a_linked_worktree_and_a_subfolder(self):
        linked = self.repo.parent / "linked"
        git(self.repo, "worktree", "add", "-q", "--detach", str(linked))
        (linked / "kept").write_text("changed here")
        tree = checkpoints.create_checkpoint(str(linked))["tree_sha"]
        self.assertEqual(git(linked, "show", f"{tree}:kept"), "changed here")
        (self.repo / "sub").mkdir()
        (self.repo / "sub" / "file").write_text("x")
        tree = checkpoints.create_checkpoint(str(self.repo / "sub"))["tree_sha"]
        self.assertEqual(git(self.repo, "show", f"{tree}:sub/file"), "x")

    def test_slow_git_costs_the_rewind_point_not_the_turn(self):
        real = checkpoints._run_git

        def slow_add(cwd, *args, **kw):
            if args[0] == "add":
                raise subprocess.TimeoutExpired("git add", 15)
            return real(cwd, *args, **kw)

        with mock.patch.object(checkpoints, "_run_git", slow_add):
            self.assertIsNone(checkpoints.create_checkpoint(str(self.repo)))

    def test_restore_brings_files_back(self):
        ckpt = checkpoints.create_checkpoint(str(self.repo))
        (self.repo / "edited").write_text("broken by the turn")
        (self.repo / "junk").write_text("junk")
        self.assertTrue(checkpoints.restore_checkpoint(str(self.repo), ckpt)["ok"])
        self.assertEqual((self.repo / "edited").read_text(), "new text")
        self.assertFalse((self.repo / "junk").exists())


if __name__ == "__main__":
    unittest.main()
