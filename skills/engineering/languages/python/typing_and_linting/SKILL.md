---
name: typing_and_linting
description: >
  Add type hints and set up mypy and ruff for a Python project: configuration
  in pyproject.toml, strictness, suppressing errors, and the checks to run.
  Use when annotating Python code, configuring a type checker or linter, or fixing their reports.
sensitivity: public
wiki:
  - ../../../../../wiki/engineering/languages/python/type_hints.md
external: []
---

# Python Typing and Linting

**Use this when:** adding annotations, setting up or tightening mypy or ruff, or fixing their output. Scope: universal; an existing project's configured strictness wins.

## Rules
- **Annotate** every function signature you write or change (parameters and return type). Annotated code is checked; a function with no annotations has its body skipped by mypy.
- **Modern syntax:** `str | None`, `list[int]`, `dict[str, int]`; `from collections.abc import Sequence, Iterable, Mapping` for parameters. No `typing.List`, `Dict` or `Optional` in new code. Generic functions use `def first[T](items: list[T]) -> T` on Python 3.12 or later.
- **`Any` is a last resort,** and only at real boundaries such as parsed JSON. Prefer `object` or a `Protocol`.
- **Suppressions name the code:** `# type: ignore[arg-type]`, never a bare `# type: ignore`, with a reason comment.
- **Configuration lives in `pyproject.toml`:** `[tool.mypy]` and `[tool.ruff]`. Tools are pinned in the dev requirements and run through `.venv/bin/`.
- **Python version:** ruff reads `project.requires-python`, so do not duplicate it as `target-version` unless there is no `[project]` table.
- **mypy settings:** new projects start with `strict = true`. An existing project turns on `check_untyped_defs = true` first, then tightens one module at a time with per-module overrides.
- **Typed libraries** ship an empty `py.typed` file in the package.
- **Third-party packages without types:** install the matching `types-*` stub package if one exists; otherwise add a per-module `ignore_missing_imports` override for that module only.
- **Do not unleash `ruff check --fix --unsafe-fixes`** on a whole tree. Safe fixes only, reviewed in the diff.

## Steps
1. Add to the dev requirements (exact pins): `mypy`, `ruff`. Install with `.venv/bin/pip install -r requirements-dev.txt`.
2. Add `[tool.mypy]` (for example `strict = true`) and `[tool.ruff]` to `pyproject.toml`.
3. Check types: `.venv/bin/mypy src tests` (or the project's source folders).
4. Lint: `.venv/bin/ruff check .`. Fix safe issues with `.venv/bin/ruff check --fix .`.
5. Format: `.venv/bin/ruff format .`; in CI use `.venv/bin/ruff format --check .`.
6. Fix reports at the cause (narrow an `X | None` with an `if`), not with `Any` or a suppression.

## Decisions
- If a codebase is mostly unannotated → annotate new and changed code first and turn on `check_untyped_defs`, rather than annotating everything at once.
- If a checker error seems wrong → reduce it to a minimal example; if it is a checker bug, suppress with a named code and a link to the issue.
- If runtime validation of outside input is needed → type hints do not do it; use real checks or a validation library.
- If the project already uses black or another formatter → keep it; do not mix two formatters.
- If unsure → grill the maintainer.
