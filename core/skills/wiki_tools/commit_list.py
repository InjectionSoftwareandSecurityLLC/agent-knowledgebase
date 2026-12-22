#!/usr/bin/env python3
"""Commit exactly the files in a changed-file list, and nothing else.

  commit_list.py --list FILE -m MESSAGE [--dry-run]

FILE holds repo-relative paths, one per line (a subagent's changed.txt, or
`git status --short` output: status codes and "old -> new" renames are
understood). Paths that exist are staged; listed paths that are gone are
staged as deletions; renames already staged with `git mv` are kept. It
refuses if anything *outside* the list is staged (another agent's `git mv`,
say), so a commit never sweeps in someone else's work: the 2026-12-08
lesson, when `git add -A` pulled another agent's renames into a commit.
Written 2026-12-08.
"""
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True)


def main(argv):
    if "--list" not in argv or "-m" not in argv:
        sys.exit(__doc__)
    lst, msg = argv[argv.index("--list") + 1], argv[argv.index("-m") + 1]
    paths = set()
    for line in open(lst, encoding="utf-8"):
        line = line.rstrip("\n")
        if not line.strip():
            continue
        if len(line) > 3 and line[2] == " " and line[:2].strip() and not os.path.exists(os.path.join(ROOT, line)):
            line = line[3:]  # a `git status --short` line
        for p in line.split(" -> "):
            p = p.strip()
            paths.add(os.path.relpath(p, ROOT) if os.path.isabs(p) else p)  # agents sometimes list absolute paths
    staged = set(git("diff", "--cached", "--name-only").stdout.split())
    stray = sorted(staged - paths)
    if stray:
        sys.exit("refusing: staged files not in the list (someone else's work?):\n  " + "\n  ".join(stray))
    for p in sorted(paths):
        full = os.path.join(ROOT, p)
        tracked = git("ls-files", "--error-unmatch", p).returncode == 0
        if os.path.exists(full):
            r = git("add", "--", p)
        elif tracked:
            r = git("rm", "-q", "--cached", "--", p)
        else:
            continue  # a rename source already staged by `git mv`
        if r.returncode:
            sys.exit(f"git failed on {p}: {r.stderr.strip()}")
    staged = git("diff", "--cached", "--name-status").stdout
    print(staged or "nothing staged")
    stray = sorted(set(git("diff", "--cached", "--name-only").stdout.split()) - paths)
    if stray:
        sys.exit("refusing: staged files not in the list:\n  " + "\n  ".join(stray))
    if "--dry-run" in argv or not staged:
        return
    r = git("commit", "-q", "-m", msg)
    if r.returncode:
        sys.exit(r.stderr)
    print(git("log", "--oneline", "-1").stdout.strip())


if __name__ == "__main__":
    main(sys.argv[1:])
