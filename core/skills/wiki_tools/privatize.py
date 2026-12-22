#!/usr/bin/env python3
"""Make pages or folders private and clear them out of public files.

  privatize.py PATH [PATH ...] [--dry-run]

PATHs are repo-relative files or folders. Every .md in them gets
`sensitivity: private`. Then, in every public .md elsewhere in wiki/, core/
and skills/:
  - an index row (a line starting "|") that links into a PATH is deleted;
  - any other line that links into a PATH is listed, for you to reword by
    hand (keep the mention as plain text with a citation, drop the link).
Exit 1 while such lines remain, so it can't be forgotten. Assets in the
folders need nothing: the export copies an asset only when an exported page
links to it. Afterwards run the merge gate with --build.
Written 2026-12-08 from the Echols privacy passes.
"""
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
LINK = re.compile(r"\]\(([^)#\s]+)")


def main(argv):
    dry = "--dry-run" in argv
    paths = [os.path.join(ROOT, p.rstrip("/")) for p in argv if p != "--dry-run"]
    if not paths:
        sys.exit(__doc__)
    for p in paths:
        if not os.path.exists(p):
            sys.exit(f"missing: {os.path.relpath(p, ROOT)}")
    inside = lambda p: any(p == d or p.startswith(d + "/") for d in paths)

    for d in paths:
        files = [d] if os.path.isfile(d) else [os.path.join(dp, f) for dp, _, fs in os.walk(d) for f in fs]
        for f in files:
            if not f.endswith(".md"):
                continue
            s = open(f, encoding="utf-8").read()
            n = re.sub(r"^sensitivity: \S+$", "sensitivity: private", s, count=1, flags=re.M)
            if n != s:
                print(f"private {os.path.relpath(f, ROOT)}")
                if not dry:
                    open(f, "w", encoding="utf-8").write(n)

    left = 0
    for top in ("wiki", "core", "skills"):
        for dp, _, fs in os.walk(os.path.join(ROOT, top)):
            for name in fs:
                f = os.path.join(dp, name)
                if not name.endswith(".md") or inside(f):
                    continue
                s = open(f, encoding="utf-8").read()
                if not re.search(r"^sensitivity: public$", s, re.M):
                    continue
                keep, dropped = [], 0
                for i, line in enumerate(s.split("\n"), 1):
                    hits = [t for t in LINK.findall(line) if "://" not in t
                            and inside(os.path.normpath(os.path.join(dp, t)))]
                    if hits and line.lstrip().startswith("|"):
                        dropped += 1
                        continue
                    if hits:
                        left += 1
                        print(f"REWORD {os.path.relpath(f, ROOT)}:{i}: {line.strip()[:160]}")
                    keep.append(line)
                if dropped:
                    print(f"index {os.path.relpath(f, ROOT)}: {dropped} row(s) dropped")
                    if not dry:
                        open(f, "w", encoding="utf-8").write("\n".join(keep))
    if left:
        print(f"{left} public line(s) still link into the private paths: reword them")
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1:])
