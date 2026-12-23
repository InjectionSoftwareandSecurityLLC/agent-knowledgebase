"""Tests for linux_test.py, with a stand-in for Docker. Run the real thing with `kb-tool linux-test`."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core.harness import linux_test as lt

# Logs every call; no image is present until pulled; `exec` prints $FAKE_OUT and exits $FAKE_CODE.
FAKE = """#!/bin/sh
echo "$*" >> "$FAKE_LOG"
case "$1 $2" in "image inspect") exit 1 ;; esac
case "$*" in *root.sh) printf "$FAKE_OUT"; exit $FAKE_CODE ;; esac
"""


@unittest.skipIf(sys.platform == "win32", "needs a shell")
class LinuxTestTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.repo = self.dir / "repo"
        self.repo.mkdir()
        (self.repo / "go.mod").write_text("module x\n")
        (self.dir / "docker").write_text(FAKE)
        (self.dir / "docker").chmod(0o755)
        self.log = self.dir / "log"
        env = {"PATH": f"{self.dir}{os.pathsep}{os.environ['PATH']}", "FAKE_LOG": str(self.log)}
        for p in (mock.patch.dict(os.environ, env),
                  mock.patch.object(lt.disk_watchdog, "status", lambda **_k: {"level": self.level, "free_gb": 12})):
            p.start()
            self.addCleanup(p.stop)
        self.level = "ok"

    def run_tool(self, *args, out="installing\\n::tests\\nfine\\n", code=0):
        shown = io.StringIO()
        with mock.patch.dict(os.environ, {"FAKE_OUT": out, "FAKE_CODE": str(code)}), contextlib.redirect_stdout(shown):
            rc = lt.main([str(self.repo), "--json", *args])
        return rc, json.loads(shown.getvalue()), self.log.read_text().splitlines() if self.log.exists() else []

    def test_pass_shows_only_test_output_and_removes_everything(self):
        rc, res, calls = self.run_tool("--docker")
        self.assertEqual((rc, res["ok"]), (0, True))
        self.assertEqual({(r["where"], r["output"]) for r in res["runs"]}, {("arch", "fine"), ("docker", "fine")})
        started = {c.split("--name ")[1].split()[0] for c in calls if c.startswith("run ")}
        self.assertEqual(set(next(c for c in calls if c.startswith("rm ")).split()[3:]), started)
        self.assertEqual(set(next(c for c in calls if c.startswith("rmi ")).split()[1:]), {lt.ARCH_IMAGE, lt.DOCKER_IMAGE})

    def test_a_failed_test_and_a_broken_setup_are_told_apart(self):
        for code, result, want in ((lt.TESTS_FAILED, "failed", 1), (lt.SETUP_FAILED, "setup failed", 2),
                                   (lt.PACKAGES_FAILED, "packages didn't install", 2), (1, "couldn't run", 2)):
            rc, res, _ = self.run_tool(code=code)
            self.assertEqual((rc, res["ok"], res["runs"][0]["result"]), (want, False, result))

    def test_keep_images(self):
        self.assertFalse([c for c in self.run_tool("--keep-images")[2] if c.startswith("rmi")])

    def test_refuses_when_disk_is_short_or_the_project_is_unknown(self):
        self.level = "warn"
        rc, res, calls = self.run_tool()
        self.assertEqual(rc, 2)
        self.assertIn("12 GB", res["error"])
        self.assertFalse([c for c in calls if c.startswith(("pull", "run"))])
        self.level = "ok"
        (self.repo / "go.mod").unlink()
        self.assertIn("--cmd", self.run_tool()[1]["error"])

    def test_copies_new_files_but_never_ignored_ones(self):
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        for name, text in ((".gitignore", ".env\n"), (".env", "SECRET"), ("odd name\n.py", "x")):
            (self.repo / name).write_text(text)
        lt.pack(self.repo, [], self.dir / "p.tar")
        with tarfile.open(self.dir / "p.tar") as tar:
            self.assertEqual(sorted(tar.getnames()), [".gitignore", "go.mod", "odd name\n.py"])
        self.assertEqual(lt.project_files(self.repo, ["go.mod"]), ["go.mod"])
        with self.assertRaises(lt.LinuxTestError):
            lt.project_files(self.repo, ["../elsewhere"])

    def test_scripts_are_valid_shell(self):
        args = lt.build_parser().parse_args(["--cmd", "echo \"it's {fine}\" 100%"])
        for kind in ("arch", "docker"):
            folder = self.dir / f"{kind}-scripts"
            lt.write_scripts(folder, kind, args, lt.STACKS[0][1:])
            for script in folder.iterdir():
                self.assertEqual(subprocess.run(["bash", "-n", str(script)], check=False).returncode, 0, script)
            self.assertIn("it's {fine}\" 100%", (folder / "tests.sh").read_text())


if __name__ == "__main__":
    unittest.main()
