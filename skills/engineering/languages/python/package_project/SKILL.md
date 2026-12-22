---
name: package_project
description: >
  Turn Python code into an installable project: pyproject.toml, src layout,
  entry points, pinned requirements, building and checking a wheel. Use when
  creating a Python package or library, adding a console command, or preparing a release.
sensitivity: public
wiki:
  - ../../../../../wiki/engineering/languages/python/packaging_and_project_layout.md
  - ../../../../../wiki/engineering/languages/python/python_virtual_environments.md
  - ../../../../../wiki/engineering/languages/python/versions_and_support.md
  - ../../../../../wiki/engineering/languages/python/command_line_programs.md
external: []
---

# Package a Python Project

**Use this when:** a Python project is meant to be installed, imported by other code, or run as a named command. Scope: universal; an existing project's own layout and build backend win.

**Best tool for the job** (maintainer, 2026-12-11): don't reach for packaging machinery you don't need. A script or internal tool is usually fine with just a `.venv` + `requirements.txt` — no `pyproject.toml`, no build. Add a real package (the rules below) only when the code must be *installed, imported by other projects, or published*. When you do build, the maintainer reaches for **setuptools or poetry**; pick whichever fits, and keep an existing project's backend.

## Rules
- **Environment first:** a project-local `.venv`, per [project_conventions](../project_conventions/SKILL.md). Never `pip install` outside it.
- **Only package when you need to.** If nothing imports or installs the code, stop at a venv + pinned `requirements.txt` and a runnable entry script. The rest of these rules apply once you're building a distributable.
- **One config file:** `pyproject.toml` with `[build-system]` (always present), `[project]` and `[tool.*]` sections. No new `setup.py`.
- **Layout:** `src/<package>/` for anything that will be built or published, and `tests/` beside it. A single-file tool needs no package.
- **Python floor:** set `requires-python` to a version still supported (check the status table at devguide.python.org/versions; 3.10 reached end of life in October 2026), and run tests on the oldest version you claim.
- **Commands:** declare them under `[project.scripts]` as `name = "package.module:main"`, and `main()` returns an int.
- **Dependencies:** `[project] dependencies` lists what the code needs, with lower bounds only where needed. A library never pins exact versions there.
- **Pins:** the project's `requirements.txt` has exact pins (`package==x.y.z`) for the installed environment, and `requirements-dev.txt` pins pytest, mypy, ruff and similar tools. Keep both in git.
- **Typed packages:** if the code ships type hints, include an empty `py.typed` file in the package.
- **No `.venv/`, `dist/` or `build/` in git:** all in `.gitignore`.

## Steps
1. `python3 -m venv .venv`, then create the layout above and `pyproject.toml`.
2. `.venv/bin/pip install -e .` for development. Install the pinned tools with `.venv/bin/pip install -r requirements-dev.txt`.
3. `.venv/bin/pip install build`, then `.venv/bin/python -m build`. It writes an sdist and a wheel to `dist/`.
4. Check the result: `unzip -l dist/*.whl` lists the package files (and `py.typed`). Install the wheel into a fresh venv and run the command.
5. Record pins: copy the exact `name==version` lines for the packages you added from `.venv/bin/pip freeze` into `requirements.txt` (or `requirements-dev.txt` for tools), and commit them with `pyproject.toml`.

## Decisions
- If the project wants automatic locking and syncing → uv with its `uv.lock` is an option (`uv sync`, `uv run --locked`); ask before switching an existing project.
- If downloads must be verified → hash-checking mode: `pip install --require-hashes -r requirements.txt`.
- If the choice of build backend matters → keep the one the project already uses; for a new project the maintainer prefers **setuptools** (universally understood) or **poetry** (deps + build + lockfile together) — pick the one that fits the job, not a fixed default.
- If installs must work on a newer interpreter than the pins were made on → re-create the venv and re-run the tests before updating pins.
- If unsure → grill the maintainer.
