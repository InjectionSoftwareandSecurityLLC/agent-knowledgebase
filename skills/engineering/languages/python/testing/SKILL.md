---
name: testing
description: >
  Write and run Python tests with pytest: layout, fixtures, parametrization,
  temporary files, environment changes and the checks before calling work done.
  Use when adding tests to Python code, fixing a bug, or reviewing a test suite.
sensitivity: public
wiki:
  - ../../../../../wiki/engineering/languages/python/testing_with_pytest.md
external: []
---

# Testing Python with pytest

**Use this when:** adding or changing Python tests, or when a Python change needs proof that it works. Scope: universal; an existing project's own test layout wins.

## Rules
- **Run through the venv:** `.venv/bin/python -m pytest`. pytest is pinned in the project's dev requirements.
- **Layout:** tests in `tests/`, files `test_*.py`, functions `test_*`. With a `src/` layout, install the project into the venv in editable mode (`.venv/bin/pip install -e .`) so tests import the installed copy.
- **Plain `assert`** statements. Compare whole values (`assert result == {"port": 8080}`) so the failure diff is useful.
- **Expected exceptions:** `with pytest.raises(KeyError, match="port"):`. Never `try`/`except` inside a test.
- **Temporary files:** the `tmp_path` fixture. **Environment variables and attributes:** `monkeypatch`. **Printed output:** `capsys`. Never write into the repository or touch the real environment.
- **Many inputs, one behaviour:** `@pytest.mark.parametrize(("text", "expected"), [...])`.
- **Fixtures** build state and clean up after `yield`. Default scope is `function`; widen scope only for read-only, expensive objects.
- **Independent tests:** each passes alone and in any order. No test depends on another's side effects.
- **No real network, clock or random numbers.** Pass a fake in, or patch with `monkeypatch`.
- **Marks:** register custom marks and make unknown ones an error with `addopts = ["--strict-markers"]` in the `[tool.pytest]` table (pytest 9 and later; `[tool.pytest.ini_options]` before). `skip` and `xfail` carry a reason string.
- **A bug fix starts with a failing test** that reproduces it, then the fix.
- **Command-line tools:** call `main([...])` with an explicit argv and check the returned status and captured output.

## Steps
1. Write the test. Run it alone: `.venv/bin/python -m pytest tests/test_x.py::test_name`. Confirm it fails for the right reason, then make it pass.
2. Run everything: `.venv/bin/python -m pytest`. Stop at the first failure while fixing: add `-x`. If that takes over half a minute, `kb-tool test [REPO]` runs the test files side by side (`--alone GLOB` for files that can't share the machine).
3. Run the other checks the project uses: `.venv/bin/ruff check .` and `.venv/bin/mypy` (see [typing_and_linting](../typing_and_linting/SKILL.md)).
4. Before calling the work done, the full suite passes with no warnings you introduced.

## Decisions
- If a test needs a service (database, HTTP server) → use a fake or a fixture that starts a local one and stops it after `yield`; never the production one.
- If a test is flaky → find the shared state, time or ordering cause; do not add retries.
- If a web service is under test → see [web_api](../web_api/SKILL.md).
- If the project uses unittest → keep its style; pytest can run those tests too.
- If unsure → grill the maintainer.
