#!/usr/bin/env python3
"""Move wiki pages or folders and fix every relative link to and from them.

  move_pages.py OLD NEW [OLD NEW ...] [--dry-run]

OLD and NEW are repo-relative files or folders. Each pair is moved with
`git mv` (so history follows), then every Markdown file in wiki/, core/ and
skills/ is rewritten: a relative link (`](path)`, or a front-matter list item
`- path.md`) that pointed into a moved path is repointed at its new place, and
links inside moved files are recomputed from their new folder. Links that
didn't involve a moved path are left byte-for-byte alone.

--dry-run prints the moves and every link that would change, and writes
nothing. Afterwards: update index READMEs (rows to add or drop), then run the
merge gate with --build. Written 2026-12-08 from the placement moves.
"""
import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
SCAN = ("wiki", "core", "skills")
LINK = re.compile(r"(\]\()([^)\s#:]+\.[A-Za-z0-9]+)(#[^)\s]*)?|(^\s*-\s+)([^\s#:]+\.md)\b", re.M)


def main(argv):
    dry = "--dry-run" in argv
    args = [a for a in argv if a != "--dry-run"]
    if not args or len(args) % 2:
        sys.exit(__doc__)
    moves = []
    for old, new in zip(args[::2], args[1::2]):
        o, n = os.path.join(ROOT, old.rstrip("/")), os.path.join(ROOT, new.rstrip("/"))
        if not os.path.exists(o):
            sys.exit(f"missing: {old}")
        if os.path.exists(n):
            sys.exit(f"already exists: {new} (move files into an existing folder one by one)")
        moves.append((o, n))

    def to_new(p):
        for o, n in moves:
            if p == o or p.startswith(o + "/"):
                return n + p[len(o):]
        return p

    def to_old(p):
        for o, n in moves:
            if p == n or p.startswith(n + "/"):
                return o + p[len(n):]
        return p

    for o, n in moves:
        print(f"move {os.path.relpath(o, ROOT)} -> {os.path.relpath(n, ROOT)}")
        if not dry:
            os.makedirs(os.path.dirname(n), exist_ok=True)
            subprocess.run(["git", "mv", o, n], cwd=ROOT, check=True)

    changed = 0
    for top in SCAN:
        for dp, _, files in os.walk(os.path.join(ROOT, top)):
            for f in files:
                if not f.endswith(".md"):
                    continue
                path = os.path.join(dp, f)
                cur_dir = os.path.dirname(to_new(path) if dry else path)
                old_dir = os.path.dirname(path if dry else to_old(path))
                text = open(path, encoding="utf-8").read()
                edits = []

                def sub(m):
                    lead, t, frag = (m.group(1), m.group(2), m.group(3)) if m.group(1) else (m.group(4), m.group(5), "")
                    if "://" in t or t.startswith("/"):
                        return m.group(0)
                    tgt_old = os.path.normpath(os.path.join(old_dir, t))
                    tgt_new = to_new(tgt_old)
                    if not os.path.exists(tgt_old if dry else tgt_new):
                        return m.group(0)  # not a link to a real file (or already dead): leave it
                    if tgt_new == tgt_old and cur_dir == old_dir:
                        return m.group(0)
                    r = os.path.relpath(tgt_new, cur_dir)
                    if r == t:
                        return m.group(0)
                    edits.append((t, r))
                    return lead + r + (frag or "")

                out = LINK.sub(sub, text)
                if edits:
                    changed += 1
                    print(f"relink {os.path.relpath(to_new(path) if dry else path, ROOT)}: {len(edits)} link(s)")
                    for a, b in edits[:5]:
                        print(f"    {a} -> {b}")
                    if not dry:
                        open(path, "w", encoding="utf-8").write(out)
    print(f"{'would relink' if dry else 'relinked'} {changed} file(s)")


if __name__ == "__main__":
    main(sys.argv[1:])
