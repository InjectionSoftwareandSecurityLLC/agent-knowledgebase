#!/usr/bin/env python3
"""Create a new project folder where the maintainer configured projects to live.

Reads `app_workspace` from core/state.md (set during setup; the maintainer's own choice, e.g.
`~/tools`) and creates `<app_workspace>/<name>`, with `git init` unless `--no-git`. It never
guesses a folder: if `app_workspace` isn't set, it stops (exit 2) so the agent asks the
maintainer and records the answer in core/state.md. An existing folder is refused (exit 1)
unless `--existing-ok`, which just prints its path.

Usage:
  new_project.py NAME [--no-git] [--existing-ok] [--json]
  new_project.py --where            # print the configured workspace only
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

KB_ROOT = Path(__file__).resolve().parents[3]
STATE = KB_ROOT / "core" / "state.md"
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
UNSET = ("", "none", "not set", "unset", "ask")


def configured_workspace(state: Path | None = None) -> Path | None:
    state = state or STATE
    try:
        text = state.read_text(encoding="utf-8")
    except OSError:
        return None
    m = re.search(r"^\|\s*app_workspace\s*\|\s*`?([^|`\n]*?)`?\s*\|", text, re.M)
    if not m:
        return None
    raw = m.group(1).strip()
    if raw.lower() in UNSET or raw.lower().startswith("not set"):
        return None
    return Path(raw).expanduser()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("name", nargs="?", help="Project folder name (letters, digits, . _ -)")
    p.add_argument("--no-git", action="store_true", help="Don't run git init")
    p.add_argument("--existing-ok", action="store_true", help="If the folder exists, print its path instead of failing")
    p.add_argument("--where", action="store_true", help="Print the configured workspace and exit")
    p.add_argument("--json", action="store_true", help="Machine-readable output")
    args = p.parse_args(argv)

    ws = configured_workspace()
    if ws is None:
        sys.stderr.write(
            f"app_workspace isn't set in {STATE}. Ask the maintainer where new projects should live, "
            "record it there (| app_workspace | `~/path` |), then run this again. Never pick a folder yourself.\n")
        return 2
    if args.where:
        print(json.dumps({"workspace": str(ws)}) if args.json else ws)
        return 0
    if not args.name or not NAME_RE.match(args.name):
        sys.stderr.write("Give a project name: letters, digits, '.', '_' or '-', starting with a letter or digit.\n")
        return 2

    target = ws / args.name
    created = False
    if target.exists():
        if not args.existing_ok:
            sys.stderr.write(f"{target} already exists. Use --existing-ok to reuse it, or pick another name.\n")
            return 1
    else:
        ws.mkdir(parents=True, exist_ok=True)
        target.mkdir()
        created = True
    git = False
    if created and not args.no_git:
        r = subprocess.run(["git", "init", "-q", "-b", "main"], cwd=target, capture_output=True, text=True)
        if r.returncode != 0:
            sys.stderr.write(f"git init failed: {r.stderr.strip()}\n")
            return 1
        git = True
    sys.stderr.write("Before the first commit, follow project_attribution in core/state.md.\n")
    out = {"path": str(target), "workspace": str(ws), "created": created, "git": git}
    print(json.dumps(out) if args.json else target)
    return 0


if __name__ == "__main__":
    sys.exit(main())
