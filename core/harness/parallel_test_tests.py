"""Tests for parallel_test.py, on throwaway projects."""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from core.harness import parallel_test as pt  # noqa: E402

OK = "def test_a(): pass\n"


@pytest.fixture
def run(tmp_path, monkeypatch, capsys):
    (tmp_path / "cfg").mkdir()
    monkeypatch.setattr(pt, "DEFAULT_CONFIG_DIR", tmp_path / "cfg")
    monkeypatch.setattr(pt.disk_watchdog, "status", lambda by: {"halted": False})
    for name in ("SIGINT", "SIGTERM", "SIGHUP"):  # put this process's handlers back afterwards
        monkeypatch.setattr(pt.signal, "signal", lambda *_a: None)
    repo = tmp_path / "repo"

    def go(files: dict[str, str], *args: str):
        for rel, text in files.items():
            (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (repo / rel).write_text(text)
        code = pt.main([str(repo), "--json", *args])
        return code, json.loads(capsys.readouterr().out)

    return go


def test_every_file_is_run_and_counted(run):
    code, out = run({"tests/test_a.py": OK, "b_test.py": OK + "import pytest\n@pytest.mark.skip\ndef test_s(): pass\n",
                     "core/c_tests.py": "import unittest\nclass T(unittest.TestCase):\n  def test_u(self): pass\n",
                     ".venv/test_no.py": "boom", "helper.py": "boom"})
    assert code == 0 and out["counts"] == {"passed": 3, "skipped": 1}
    assert {f["file"] for f in out["files"]} == {"tests/test_a.py", "b_test.py", "core/c_tests.py"}


def test_a_failure_and_a_file_without_tests_both_fail_the_run(run):
    code, out = run({"test_a.py": OK, "test_bad.py": "def test_x(): assert 1 == 2\n", "test_empty.py": "x = 1\n", "test_broken.py": "import nope_nope\n"})
    by = {f["file"]: f for f in out["files"]}
    assert code == 1 and by["test_a.py"]["ok"]
    assert "assert 1 == 2" in by["test_bad.py"]["output"]
    assert by["test_empty.py"]["note"] == "no tests ran" and not by["test_empty.py"]["ok"]
    assert not by["test_broken.py"]["ok"]


def test_a_program_named_like_a_test_file_is_left_alone(run):
    code, out = run({"test_a.py": OK, "speed_test.py": "raise SystemExit(3)\n", "_site/test_old.py": "assert False\n"})
    assert (code, [f["file"] for f in out["files"]]) == (0, ["test_a.py"])


def test_files_overlap_unless_told_to_run_alone(run):
    body = "import time, pathlib\ndef test_a():\n  t = time.time(); time.sleep(1); open(__file__ + '.t', 'w').write(f'{t} {time.time()}')\n"
    files = {f"test_{n}.py": body for n in "abc"}
    code, _ = run(files, "-j", "3", "--alone", "test_c.py")
    assert code == 0
    root = Path(pt.DEFAULT_CONFIG_DIR).parent / "repo"
    a, b, c = (tuple(map(float, (root / f"test_{n}.py.t").read_text().split())) for n in "abc")
    assert a[0] < b[1] and b[0] < a[1], "a and b ran at the same time"
    assert c[0] >= max(a[1], b[1]), "c ran after them"


def test_a_file_that_hangs_is_stopped(run):
    code, out = run({"test_a.py": "import time\ndef test_a(): time.sleep(60)\n"}, "--timeout", "0.03")
    assert code == 1 and "stopped after" in out["files"][0]["note"]


def test_slowest_first_and_unknown_before_that():
    assert pt.slowest_first(["a", "b", "new", "c"], {"a": 1, "b": 9, "c": 5}) == ["new", "b", "c", "a"]


def test_nothing_to_run_is_an_error(run, tmp_path):
    code, out = run({"readme.md": ""})
    assert code == 2 and "No Python test files" in out["error"]
    code, out = run({"test_a.py": OK}, "test_gone.py")
    assert code == 2 and "test_gone.py" in out["error"]


@pytest.mark.skipif(os.name == "nt", reason="POSIX signals")
def test_stopping_it_stops_the_tests(tmp_path):
    (tmp_path / "test_a.py").write_text(f"import os, time\ndef test_a():\n  open({str(tmp_path / 'pid')!r}, 'w').write(str(os.getpid()))\n  for _ in range(600): time.sleep(0.1)\n")
    proc = subprocess.Popen([sys.executable, pt.__file__, str(tmp_path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(300):
        if (tmp_path / "pid").exists() and (tmp_path / "pid").read_text():
            break
        time.sleep(0.1)
    child = int((tmp_path / "pid").read_text())
    proc.send_signal(signal.SIGTERM)
    assert proc.wait(20) == 128 + signal.SIGTERM
    for _ in range(50):
        try:
            os.kill(child, 0)
        except ProcessLookupError:
            return
        time.sleep(0.1)
    pytest.fail("the test process is still running")
