---
name: pull_requests
description: >
  Write a pull request people can judge quickly, and bring two diverged
  branches together without losing work. Use when opening or rewriting a pull
  request, or when a merge or rebase has conflicts.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/practices/git_workflows_and_history.md
external: []
---

# Pull Requests

**Use this when:** a change is ready for someone else to look at, or a merge has conflicts. Review it first with [change_review](../change_review/SKILL.md). Opening, pushing and merging need the maintainer's OK.

## The description

```markdown
## Summary
<the smallest picture that makes the point>

## Evidence
- **Before:** <screenshot, output or failing test>
- **After:** <screenshot, output or passing test>

## Merge risk
**Undo:** easy, or one-way and why
**Could break:** <who or what it reaches>
```

## Rules
- **Show the change, then explain it.** Pick one or two pictures:

| The point is | Show |
|---|---|
| Logic | a few lines of pseudocode |
| What calls what | a call tree |
| A page's structure | a component tree |
| A reorganisation | a shallow file tree, with a word on each folder |
| Parts talking to each other | a sequence or flow diagram |
| A change to any of these | the same picture as a diff, with `+` and `-` |

- **Evidence is something you ran or saw.** A screenshot for anything visible, otherwise the test that failed before and passes now. If there's none, say so.
- **Undo:** deleting data, changing a public interface or a stored format, and anything sent to people are one-way.
- Skip the preamble, and use the project's own terms.
- One change per pull request. A tidy-up that isn't needed for it goes in its own.

## Steps: merge conflicts
1. See where things stand: which branches, which files, how far in.
2. For each conflict, find out **why** each side changed (commits, pull request, issue).
3. Keep both intentions where they fit. Where they can't, keep the one that serves the goal of the merge, and write down what was dropped.
4. Add nothing new while resolving.
5. Run the project's checks, fix what the merge broke, then finish it.

## Decisions
- **Whether a change needs one depends on the project** (maintainer, 2026-12-11). If the project has a pull request convention (its `AGENTS.md`, `CONTRIBUTING.md`, a template, a protected main branch) or the maintainer says it needs one → follow that. Otherwise, on a small app, work straight on main. Every push still needs the maintainer's OK ([git](../../../../core/conventions/git.md)).
- If a conflict can't be settled from the history → ask the maintainer before choosing. Leave the merge in progress rather than guessing.
- If unsure → grill the maintainer.
