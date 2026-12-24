#!/usr/bin/env python3
"""Run a Python project's test files side by side (`kb-tool test`).

Each test file runs in its own process, a few at a time, the slowest first (times from earlier
runs are remembered). One line per file says how many tests ran and how long they took. A file
that runs no tests counts as a failure, so nothing is skipped unnoticed.

  kb-tool test [REPO] [-j JOBS] [--alone GLOB]... [--timeout MINUTES] [--lines N] [--json] [FILE...]

--alone runs matching files one at a time after the rest: use it for tests that share a port, a
container name or a file. Uses the project's own .venv or venv if there is one. Other languages'
test commands (go test, cargo test, vitest) already run side by side.

Exit codes: 0 all passed, 1 something failed, 2 the tests couldn't be run.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from core.harness import disk_watchdog  # noqa: E402
from core.harness.config import DEFAULT_CONFIG_DIR, write_private_json  # noqa: E402

PATTERNS = ("test_*.py", "*_test.py", "*_tests.py")
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "build", "dist", "_site", ".tox", "site-packages"}
COUNT_RE = re.compile(r"(\d+) (passed|failed|errors?|skipped|xfailed|xpassed|deselected)\b")
NO_TESTS = 5  # pytest's exit code when it collected nothing


class TestRunError(RuntimeError):
    """The tests couldn't be run at all."""


def is_tool(file: Path) -> bool:
    """`speed_test.py` may be a program rather than tests: then nothing in it is named like a test."""
    return file.name.endswith("_test.py") and not re.search(r"^\s*(async )?def test_|^class \w+\(.*TestCase", file.read_text(encoding="utf-8", errors="replace"), re.MULTILINE)


def find_files(repo: Path) -> list[str]:
    found = []
    for folder, dirs, names in os.walk(repo):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not (Path(folder, d) / "pyvenv.cfg").exists()]
        found += [str(Path(folder, n).relative_to(repo)) for n in names if any(fnmatch.fnmatch(n, p) for p in PATTERNS) and not is_tool(Path(folder, n))]
    return sorted(found)


def find_python(repo: Path) -> str:
    for rel in (".venv/bin/python", "venv/bin/python", ".venv/Scripts/python.exe", "venv/Scripts/python.exe"):
        if (repo / rel).exists():
            return str(repo / rel)
    return sys.executable


class Run:
    def __init__(self, repo: Path, python: str, timeout_min: float) -> None:
        self.repo, self.python, self.timeout = repo, python, timeout_min * 60
        self.stopping = False
        self._procs: set[subprocess.Popen] = set()
        self._lock = threading.Lock()

    def one(self, rel: str) -> dict:
        began = time.monotonic()
        argv = [self.python, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--color=no", rel]
        # Filtering would shorten the output we count from; the parallel-chats lock would make every
        # `git` in a test's own throwaway repository wait for the others.
        env = {k: v for k, v in os.environ.items() if k != "KB_PARALLEL_DIR"} | {"KB_TOOL_FILTER": "0"}
        with self._lock:
            if self.stopping:
                return {"file": rel, "ok": False, "seconds": 0, "counts": {}, "note": "not run", "output": ""}
            proc = subprocess.Popen(argv, cwd=self.repo, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, errors="replace", start_new_session=True)
            self._procs.add(proc)
        try:
            out, _ = proc.communicate(timeout=self.timeout)
            note = ""
        except subprocess.TimeoutExpired:
            self._kill(proc)
            out, _ = proc.communicate()
            note = f"stopped after {self.timeout / 60:g} minutes"
        finally:
            with self._lock:
                self._procs.discard(proc)
        last = next((ln for ln in reversed(out.splitlines()) if COUNT_RE.search(ln)), "")
        counts = {kind.rstrip("s") if kind == "errors" else kind: int(n) for n, kind in COUNT_RE.findall(last)}
        if proc.returncode == NO_TESTS:
            note = "no tests ran"
        return {"file": rel, "ok": proc.returncode == 0 and not note, "seconds": round(time.monotonic() - began, 1),
                "counts": counts, "note": note, "output": out}

    @staticmethod
    def _kill(proc: subprocess.Popen) -> None:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (AttributeError, ProcessLookupError, PermissionError):
            proc.kill()

    def stop(self) -> None:
        self.stopping = True
        for proc in list(self._procs):
            self._kill(proc)


def slowest_first(files: list[str], times: dict[str, float]) -> list[str]:
    """Files never timed go first: they might be slow."""
    return sorted(files, key=lambda f: (-times.get(f, float("inf")), f))


def show(result: dict, lines: int) -> str:
    said = ", ".join(f"{n} {kind}" for kind, n in result["counts"].items())
    text = f"{'ok  ' if result['ok'] else 'FAIL'} {result['file']}  {result['seconds']:g}s  {', '.join(x for x in (said, result['note']) if x)}"
    if not result["ok"] and result["output"]:
        text += "\n" + "\n".join("     " + ln for ln in result["output"].rstrip().splitlines()[-lines:])
    return text


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="kb-tool test", description="Run a Python project's test files side by side.")
    ap.add_argument("repo", nargs="?", default=".")
    ap.add_argument("files", nargs="*", help="test files, relative to the project (default: all)")
    ap.add_argument("-j", "--jobs", type=int, default=max(1, min(6, (os.cpu_count() or 2) // 2)), help="files at once (default: half the CPUs, at most 6)")
    ap.add_argument("--alone", action="append", default=[], metavar="GLOB", help="run matching files one at a time, after the rest")
    ap.add_argument("--timeout", type=float, default=10, help="minutes per file (default 10)")
    ap.add_argument("--lines", type=int, default=40, help="lines of output to show for a file that fails")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    repo = Path(args.repo).expanduser().resolve()
    times_path = DEFAULT_CONFIG_DIR / "test_times.json"
    run = None
    try:
        if not repo.is_dir():
            raise TestRunError(f"No such folder: {repo}")
        files = args.files or find_files(repo)
        missing = [f for f in files if not (repo / f).is_file()]
        if missing or not files:
            raise TestRunError(f"No such test file: {', '.join(missing)}" if missing else f"No Python test files in {repo}")
        python = find_python(repo)
        if subprocess.run([python, "-c", "import pytest"], capture_output=True, cwd=repo).returncode != 0:
            raise TestRunError(f"pytest isn't installed for {python}")
        disk = disk_watchdog.status(by="test")
        if disk["halted"]:
            raise TestRunError(disk_watchdog.halt_message(disk))
        try:
            all_times = json.loads(times_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            all_times = {}
        times = dict(all_times.get(str(repo)) or {})
        alone = [f for f in files if any(fnmatch.fnmatch(f, g) or fnmatch.fnmatch(Path(f).name, g) for g in args.alone)]
        together = slowest_first([f for f in files if f not in alone], times)

        run = Run(repo, python, args.timeout)

        def stop(signum: int, _frame: object) -> None:
            run.stop()
            raise SystemExit(128 + signum)

        for name in ("SIGINT", "SIGTERM", "SIGHUP"):
            if hasattr(signal, name):
                signal.signal(getattr(signal, name), stop)
        began, results = time.monotonic(), []

        def report(result: dict) -> None:
            results.append(result)
            if not args.json:
                print(show(result, args.lines), flush=True)

        with ThreadPoolExecutor(max(1, args.jobs)) as pool:
            for result in pool.map(run.one, together):
                report(result)
        for rel in alone:
            report(run.one(rel))
    except TestRunError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}) if args.json else f"test: {exc}", file=sys.stdout if args.json else sys.stderr)
        return 2
    finally:
        if run:
            run.stop()

    times.update({r["file"]: r["seconds"] for r in results if r["ok"]})
    all_times[str(repo)] = times
    write_private_json(times_path, all_times)
    failed = [r["file"] for r in results if not r["ok"]]
    totals: dict[str, int] = {}
    for r in results:
        for kind, n in r["counts"].items():
            totals[kind] = totals.get(kind, 0) + n
    wall = round(time.monotonic() - began, 1)
    if args.json:
        for r in results:
            r["output"] = "" if r["ok"] else "\n".join(r["output"].rstrip().splitlines()[-args.lines:])
        print(json.dumps({"ok": not failed, "seconds": wall, "counts": totals, "files": results}, indent=2))
    else:
        one_by_one = sum(r["seconds"] for r in results)
        print(f"\n{'FAILED: ' + ', '.join(failed) if failed else 'All passed'}. {len(results)} files, "
              f"{', '.join(f'{n} {k}' for k, n in totals.items()) or 'no tests'}, {wall:g}s ({one_by_one:.0f}s one after another).")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
