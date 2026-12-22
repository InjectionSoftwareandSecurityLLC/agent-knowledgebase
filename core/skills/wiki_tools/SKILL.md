---
name: wiki_tools
description: >
  Scripts for repeatable wiki maintenance: move pages or folders and fix
  every link, make pages private and clear them from public files, survey a
  book's pages for versions by other sources, and commit exactly a
  changed-file list. Use these instead of redoing the work by hand or with
  one-off scripts.
sensitivity: public
wiki: []
external: []
---

# Wiki Tools

**Use this when:** a task moves, relabels, surveys or commits wiki pages. Each script was written after the job was done once by hand ([workflow](../../conventions/workflow.md): "Codify what repeats"). Run them with `.venv/bin/python -I core/skills/wiki_tools/<script>`. Every one has `--dry-run` (except the survey, which only reads) and prints its full usage when run with no arguments.

| Script | Does | Instead of |
|---|---|---|
| [`move_pages.py`](move_pages.py) `OLD NEW ...` | `git mv`, then repoints every relative link to and from the moved paths across wiki/, core/, skills/ | hand `git mv` plus sed on links (breaks links; once dropped `](` in nine READMEs) |
| [`privatize.py`](privatize.py) `PATH ...` | sets `sensitivity: private`, drops public index rows that link in, lists other public lines to reword; exits 1 until none are left | relabelling by hand and hunting links |
| [`caption.py`](caption.py) `PAGE IMAGE --caption T [--alt T]` | changes one image's caption or alt text, nothing else; refuses straight quotes; `--list` shows a page's images | one-off regex scripts (three agents each wrote one in figure review round 2) |
| [`commit_list.py`](commit_list.py) `--list FILE -m MSG` | stages exactly the listed paths (renames, deletions) and refuses if anything else is staged | `git add -A`, which once swept another agent's renames into a commit |
| [`kb_sync.py`](kb_sync.py) `status\|pull\|commit\|push` | serializes git operations behind `.git/kb-git.lock`, enforces `--ff-only` pulls, gates commits with `integrity_check.py --quick`, and requires explicit `--confirm` per push | concurrent git index collisions or accidental pushes across devices |

## Rules
- **After any of them, run the merge gate** ([delegate](../delegate/SKILL.md)): `merge_gate.py --list FILE --build`. The gate now also fails on dead relative links and links whose `](` was lost.
- **Index rows are yours:** `move_pages.py` fixes links, not tables. Add or drop README rows, and rename an index title if a folder's meaning changed.
- **`privatize.py`'s REWORD lines are judgement:** keep the mention as plain text with a citation (e.g. "the book's Charging and Programming Water, ch. 16"), drop only the link.
- **The survey proposes, the maintainer rules:** a page with no version in the same folder or family may still be a variant of one elsewhere (Modern-Day Bibliomancy vs Bibliomancy). Judge by method and purpose; ask on borderline cases.
- **A tool that misbehaves gets fixed here,** not worked around in a one-off script.
