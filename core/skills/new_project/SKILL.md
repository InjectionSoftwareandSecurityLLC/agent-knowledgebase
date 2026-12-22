---
name: new_project
description: >
  Create a new app or project folder in the workspace the maintainer configured
  (`app_workspace` in core/state.md), never in a folder the agent picks. Use
  before starting any new project, repo or app outside the knowledgebase.
sensitivity: public
wiki: []
external: []
---

# New Project

**Use this when:** a task needs a new project, repo or app outside the knowledgebase.

## Rules
- **Projects live where the maintainer configured them** (maintainer, 2026-12-17): create every new project with [`new_project.py`](new_project.py), which reads `app_workspace` from `core/state.md`. Never `mkdir` a project in `~` or anywhere else by habit.
- **Never guess the workspace.** If the script says `app_workspace` isn't set (exit 2), ask the maintainer and record the answer in `core/state.md`.
- **Credit as configured:** before the first commit, follow `project_attribution` in `core/state.md` ([workflow](../../conventions/workflow.md)).
- **Pushing needs the maintainer's OK**, one approval per push (`pushing` in `core/state.md`).

## Steps
1. Create it (prints the path; `git init -b main` unless `--no-git`):
   ```sh
   .venv/bin/python -I core/skills/new_project/new_project.py <name>
   ```
   `--where` prints the configured workspace only; `--existing-ok` reuses a folder that's already there; `--json` for scripts.
2. Work in the printed path. If the project will be worked on again, offer a project map in projects (not included in this export).

## Decisions
- If the name is taken (exit 1) → ask whether to reuse it (`--existing-ok`) or pick another name.
- If the maintainer wants a project somewhere else this one time → do it where they say, and ask whether `app_workspace` should change.
- If unsure → grill the maintainer.
