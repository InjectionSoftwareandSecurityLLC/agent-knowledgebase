#!/usr/bin/env python3
"""Carry private commits over to an existing open-source checkout, without overwriting its own.

Usage:
  port.py BASE [--rev HEAD] --to DIR [--dry-run] [--no-tests]

BASE is the private commit just before the change (e.g. HEAD~2). The tool exports BASE and --rev
with `share.py --oss`, so exclusions, stubs and link rewriting are the same as in a full export,
and applies only what differs between the two:
  - a public file that still matches the BASE export is replaced
  - one that has its own changes gets a three-way merge
  - an overlapping change is a conflict: that file is left alone and listed
It stops before writing anything if the new export has a possible leak, or if a file it needs has
uncommitted changes. Then it runs the unit tests there and compares them with the tests before.

It never commits or publishes. Exit code 0: ready to review. 1: refused, a conflict, or a new test
failure. 2: bad arguments. Standard library only (tests need pytest).
"""
import argparse
import filecmp
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def git(repo, *args, check=True):
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if check and r.returncode:
        sys.exit(f"port: git {args[0]} failed in {repo}: {r.stderr.strip()}")
    return r.stdout.strip()


def export(rev, out, strict):
    cmd = [sys.executable, str(HERE / "share.py"), "--oss", "--rev", rev, "--out", str(out)]
    r = subprocess.run(cmd + (["--strict-leaks"] if strict else []), capture_output=True, text=True)
    if r.returncode:
        print(r.stdout[r.stdout.rfind("Possible leaks"):] if "Possible leaks" in r.stdout else r.stdout[-2000:])
        sys.exit(f"port: the export of {rev} was refused. {r.stderr.strip()[-500:]}")


def files(root):
    return {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts}


def same(a, b):
    return a.is_file() and b.is_file() and filecmp.cmp(a, b, shallow=False)


def plan(old, new, pub, merged):
    """{path: (action, source)} with action copy | delete | merge | conflict."""
    todo = {}
    for rel in sorted(files(old) | files(new)):
        o, n, p = old / rel, new / rel, pub / rel
        if same(o, n) or same(n, p) or (not n.exists() and not p.exists()):
            continue
        if same(o, p) or (not o.exists() and not p.exists()):
            todo[rel] = ("copy", n) if n.exists() else ("delete", None)
        elif o.exists() and n.exists() and p.exists():
            r = subprocess.run(["git", "merge-file", "-p", str(p), str(o), str(n)], capture_output=True)
            if r.returncode == 0:
                out = merged / rel
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(r.stdout)
                shutil.copymode(p, out)
                todo[rel] = ("merge", out)
            else:
                todo[rel] = ("conflict", None)
        else:
            todo[rel] = ("conflict", None)
    return todo


def failing(pub):
    """Failed test ids in the public checkout, or None if the tests couldn't run."""
    tests = sorted(str(p.relative_to(pub)) for p in (pub / "core" / "harness").glob("*_tests.py"))
    if not tests:
        return set()
    env = {k: v for k, v in os.environ.items() if not k.startswith("KB_")}
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *tests],
                       cwd=pub, env=env, capture_output=True, text=True)
    if r.returncode not in (0, 1):
        print((r.stdout + r.stderr)[-1500:])
        return None
    return set(re.findall(r"^(?:FAILED|ERROR) (\S+)", r.stdout, re.M))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("base", help="private commit just before the change")
    ap.add_argument("--rev", default="HEAD", help="private commit to carry over (default: HEAD)")
    ap.add_argument("--to", required=True, help="the open-source checkout")
    ap.add_argument("--dry-run", action="store_true", help="show what would change; write nothing")
    ap.add_argument("--no-tests", action="store_true")
    args = ap.parse_args()
    pub = Path(args.to).expanduser().resolve()
    if not (pub / ".git").exists() or pub == ROOT:
        ap.error(f"--to must be another git checkout: {pub}")
    base, rev = (git(ROOT, "rev-parse", "--verify", r + "^{commit}") for r in (args.base, args.rev))

    with tempfile.TemporaryDirectory(prefix="kb-port-") as td:
        old, new, merged = Path(td, "old"), Path(td, "new"), Path(td, "merged")
        export(base, old, strict=False)
        export(rev, new, strict=True)
        todo = plan(old, new, pub, merged)
        if not todo:
            print("port: nothing to carry over.")
            return 0
        for rel, (action, _) in todo.items():
            print(f"  {action:<8} {rel}")
        dirty = {ln[3:].strip('"') for ln in git(pub, "status", "--porcelain", "-uall").splitlines()} & set(todo)
        if dirty:
            sys.exit("port: uncommitted changes in the public copy, commit them first: " + ", ".join(sorted(dirty)))
        conflicts = [r for r, (a, _) in todo.items() if a == "conflict"]
        if args.dry_run:
            return 1 if conflicts else 0
        before = set() if args.no_tests else failing(pub)
        for rel, (action, src) in todo.items():
            dest = pub / rel
            if action == "delete":
                dest.unlink()
            elif action in ("copy", "merge"):
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dest)

    print(f"port: {len(todo) - len(conflicts)} file(s) written to {pub}, not committed. Leak scan: clean.")
    if conflicts:
        print("port: merge these by hand: " + ", ".join(conflicts))
    if args.no_tests:
        return 1 if conflicts else 0
    after = failing(pub)
    if before is None or after is None:
        print("port: the tests couldn't run; run them yourself before committing.")
        return 1
    fresh = sorted(after - before)
    print(f"port: tests: {len(fresh)} new failure(s), {len(after & before)} that failed before too.")
    for t in fresh:
        print(f"  NEW FAIL {t}")
    return 1 if fresh or conflicts else 0


if __name__ == "__main__":
    sys.exit(main())
