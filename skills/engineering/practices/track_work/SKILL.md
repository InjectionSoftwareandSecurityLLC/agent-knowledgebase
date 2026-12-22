---
name: track_work
description: >
  Keep a project's planned work where people and agents can both pick it up:
  GitHub or GitLab issues, or plain files in the repo. Use when setting up a
  project's tracking, filing slices as issues, or finding what can be started
  next.
sensitivity: public
wiki: []
external: []
---

# Track Work in a Project

**Use this when:** a project outside the knowledgebase needs its specs and slices recorded. The knowledgebase's own work stays in `core/tasks.md`.

## Rules
- **Use what the project already uses.** For something new and solo, files in the repo are enough. Move to issues once other people report things.
- **Write it down once:** a line in the project's `AGENTS.md` says where work is tracked and which labels mean what.
- **One item per slice,** naming what blocks it. An item can start when everything blocking it is closed.
- **Claim before starting,** so two agents don't take the same one.
- **Issues are public on a public repo,** and filing one is posting. Draft them and get the maintainer's yes, then check which repo they'll go to: in a fork, the tool may choose the original project.

## Files in the repo
- `<plans folder>/<feature>/spec.md`, and one file per slice beside it: `01_<name>.md`, `02_<name>.md`, with blockers first.
- Each starts with `Status: open | claimed | done` and `Blocked by: 01, 02`. It then says what it delivers and how to tell it's done. Notes go at the end.

## GitHub issues (`gh`)

| To | Run |
|---|---|
| Check the target | `gh repo view --json nameWithOwner` |
| File one | `gh issue create --title "…" --body-file slice.md` |
| Put it under a parent | `gh issue create --parent <n> …` |
| Say what blocks it | `gh issue edit <n> --add-blocked-by <blocker>` |
| Read it with its comments | `gh issue view <n> --json number,title,body,labels,comments` |
| Claim it | `gh issue edit <n> --add-assignee @me` |
| Close it with a reason | `gh issue comment <n> --body "…"`, then `gh issue close <n>` |

Parents and blockers as options need `gh` 2.94 or newer, according to the guide this comes from. Check `gh issue create --help`. On older versions, write `Part of #n` and `Blocked by: #n` at the top of the issue. Issues and pull requests share one set of numbers, so `#42` may be either.

On GitLab the same habits apply with `glab` and merge requests. Check its `--help` for the commands.

## Steps
1. Settle where the work lives, and write that line in `AGENTS.md`.
2. File the spec, then the slices from [spec_and_slices](../spec_and_slices/SKILL.md) with blockers first, so later ones can point to real numbers.
3. To find the next piece: open, unblocked, unclaimed, lowest number first.
4. When it's done, record the result on the item, close it, and see what that unblocked.

## Decisions
- If requests come from other people → [incoming_requests](../incoming_requests/SKILL.md).
- If the list and the code disagree → believe the code and fix the list.
- If unsure → grill the maintainer.
