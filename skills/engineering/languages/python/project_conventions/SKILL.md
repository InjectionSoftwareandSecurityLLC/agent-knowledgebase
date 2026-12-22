---
name: project_conventions
description: >
  The maintainer's conventions for Python in any project: a project-local .venv is
  required, with pinned requirements and scripts run through the venv. Use
  whenever Python is written, run, or added to a project.
sensitivity: public
wiki:
  - ../../../../../wiki/engineering/languages/python/python_virtual_environments.md
  - ../../../../../wiki/engineering/languages/python/packaging_and_project_layout.md
  - ../../../../../wiki/engineering/languages/python/versions_and_support.md
  - ../../../../../wiki/engineering/languages/python/data_model_and_iteration.md
  - ../../../../../wiki/engineering/languages/python/errors_and_logging.md
external: []
---

# Python Project Conventions

**Use this when:** any Python is involved in any project. Scope: **universal.**

## Rules
- **Every project uses a project-local `.venv`. This is a core convention, never skipped.** Don't install into the system Python or a global environment.
- **The one exception:** scripts that use only the standard library (nothing to install) can run with plain `python3`. Say so in the script's header. The moment a dependency is added, the project gets a `.venv`.
- `.venv/` is in `.gitignore`.
- Dependencies go in `requirements.txt` with **exact pinned versions** (`package==x.y.z`).
- Run project scripts through the venv (`.venv/bin/python tools/x.py`), or activate it first.
- Build scripts that need Python **check the venv exists** and, if it doesn't, print the exact command to create it.
- In CI, the runner is disposable. Installing `requirements.txt` straight into it is acceptable.

## Steps
1. `python3 -m venv .venv`
2. `.venv/bin/pip install -r requirements.txt` (or install new packages, then `.venv/bin/pip freeze` the ones you added into `requirements.txt`).
3. Add `.venv/` to `.gitignore`.

## Decisions
- If a tool needs browser binaries (e.g. Playwright) → install them through the venv (`.venv/bin/playwright install chromium`) and have the build check they're present.
- If unsure → grill the maintainer.
