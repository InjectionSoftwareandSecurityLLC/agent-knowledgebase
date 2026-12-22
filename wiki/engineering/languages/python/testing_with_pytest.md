---
title: Testing Python with pytest
summary: How pytest finds and runs tests, how fixtures, parametrization and built-in helpers keep tests short, and the habits that keep a test suite trustworthy.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/python/testing/SKILL.md
  - ../../../../skills/engineering/languages/python/web_api/SKILL.md
external: []
last_verified: 2026-12-11
---

# Testing Python with pytest

> **In short:** pytest runs plain functions named `test_*` in files named `test_*.py` and uses ordinary `assert` statements, rewriting them so a failure shows the values involved. Fixtures build the things tests need and clean up afterwards. `parametrize` runs one test over many inputs. Built-in fixtures cover temporary files, environment changes and captured output. Test behaviour through the public interface, and make each test independent of the others.

## Discovery and layout

By default pytest recurses through directories and collects `test_*.py` and `*_test.py` files, then collects test functions from them.[^collect] The naming rules can be changed through `python_files`, `python_classes` and `python_functions` in configuration.[^collect]

The pytest good-practices page strongly suggests a `src` layout, especially with the default `prepend` import mode, because it prevents many common pitfalls. Without an editable install, `PYTHONPATH=src pytest`, or the `pythonpath` configuration setting, lets tests import the local copy.[^good] A typical tree:

<!-- check: skip: directory layout, not code -->
```text
project/
├── pyproject.toml
├── src/mypkg/...
└── tests/
    ├── conftest.py
    └── test_settings.py
```

`python -m pytest` and `pytest` behave nearly the same, except that the first adds the current directory to `sys.path`.[^pythonpath] That difference is a classic reason for a test passing under one command and failing under the other.

Configuration lives in `pyproject.toml`. Since pytest 9.0 the native `[tool.pytest]` table is supported, using real TOML types. The older `[tool.pytest.ini_options]` table still works.[^customize]

## Plain asserts

Write `assert actual == expected`. pytest rewrites `assert` statements before they run, so a failure reports the values: for a dictionary comparison it shows which items differ.[^assert] You can add a message after a comma. For code that must raise, use `pytest.raises` as a context manager and `match=` to check the message. `pytest.approx` compares floats with a tolerance.[^assert]

## Fixtures

A fixture is a function that supplies something to tests, requested by naming it as a parameter. A fixture with `yield` instead of `return` runs its teardown after the yield, once the test is done. The docs recommend yield fixtures for cleanup.[^fixtures] Scope controls how often it is built: `function` (the default), `class`, `module`, `package` or `session`.[^fixtures] Fixtures placed in `conftest.py` are shared by the tests in that directory.[^fixtures] Prefer narrow scope. A wide-scope fixture that tests mutate lets one test break another.

Built-in fixtures you will use constantly:

- `tmp_path`: a `pathlib.Path` to a temporary directory unique to each test function.[^tmp]
- `monkeypatch`: sets environment variables or replaces attributes, and every change is undone after the test.[^monkey]
- `capsys`: captures what the test prints.

<!-- check: run -->
```python
import json
from pathlib import Path

import pytest


def load_settings(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if "port" not in data:
        raise KeyError("port")
    return data


@pytest.fixture
def settings_file(tmp_path: Path) -> Path:
    path = tmp_path / "settings.json"
    path.write_text('{"port": 8080}', encoding="utf-8")
    return path


def test_load_settings(settings_file: Path) -> None:
    assert load_settings(settings_file) == {"port": 8080}


def test_missing_port(tmp_path: Path) -> None:
    path = tmp_path / "empty.json"
    path.write_text("{}", encoding="utf-8")
    with pytest.raises(KeyError, match="port"):
        load_settings(path)


@pytest.mark.parametrize(
    ("text", "expected"),
    [("1", 1), ("  7 ", 7), ("-3", -3)],
)
def test_int_parsing(text: str, expected: int) -> None:
    assert int(text) == expected


def test_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    import os

    monkeypatch.setenv("APP_MODE", "test")
    assert os.environ["APP_MODE"] == "test"


def test_prints(capsys: pytest.CaptureFixture[str]) -> None:
    print("hello")
    assert capsys.readouterr().out == "hello\n"
```

This file passes under pytest 9.2 (7 tests). It shows each helper once.

## Parametrization and subtests

`@pytest.mark.parametrize` runs a test once for each set of arguments, and each set is reported separately. Stacking several `parametrize` decorators gives all combinations.[^param] When the values are not known until the test runs, pytest 9.0 added subtests, which group assertions inside one test. The docs describe the feature as experimental: its behaviour, especially how failures are reported, may change.[^subtests]

## Marks, skips and expected failures

Register your own marks in configuration. Unregistered marks emit a warning so that a typo does not silently change what runs.[^marks] A test marked `xfail` is expected to fail. By default neither an expected failure (XFAIL) nor an unexpected pass (XPASS) fails the run, and `strict=True` changes that so an unexpected pass is a failure.[^skip] Use `skip` and `xfail` with a stated reason and a ticket or note, and review them, or they pile up.

## Running and debugging

`pytest -x` stops after the first failure. `pytest --maxfail=2` stops after two. `pytest --pdb` drops into the debugger at a failure.[^failures] Select one test by its module path and `::` separators, for example `pytest tests/test_settings.py::test_missing_port`.[^usage]

## What makes tests good

These are judgements drawn from how the tools behave, not rules from the docs:

- **Test behaviour, not structure.** A test that asserts a private helper was called breaks on every refactor.
- **Independent tests.** Each builds its own state, through fixtures, and passes in any order and alone.
- **No real network or clock.** Replace them with a fake you pass in, or with `monkeypatch`.
- **Failure messages that explain.** Compare whole values so the diff is useful, instead of a chain of small asserts.
- **A fast suite.** If running tests takes too long, people stop running them.

## Traps

- **A fixture with wide scope that tests modify.** Order-dependent failures follow.
- **Importing the tested code by relative path** or modifying `sys.path` in tests. Install the project in editable mode into the venv instead.
- **Tests that pass by importing the wrong copy** of the code, which the flat layout allows. See [Packaging and Project Layout](packaging_and_project_layout.md).
- **Catching exceptions in a test** with `try`/`except` instead of `pytest.raises`: the test passes when nothing is raised.

[^collect]: pytest documentation, [Changing standard (Python) test discovery](https://docs.pytest.org/en/stable/example/pythoncollection.html) (accessed 2026-12-11).
[^good]: pytest documentation, [Good Integration Practices](https://docs.pytest.org/en/stable/explanation/goodpractices.html) (accessed 2026-12-11).
[^pythonpath]: pytest documentation, [pytest import mechanisms and sys.path/PYTHONPATH](https://docs.pytest.org/en/stable/explanation/pythonpath.html), "Invoking pytest versus python -m pytest" (accessed 2026-12-11).
[^customize]: pytest documentation, [Configuration](https://docs.pytest.org/en/stable/reference/customize.html), "pyproject.toml" (accessed 2026-12-11).
[^assert]: pytest documentation, [How to write and report assertions in tests](https://docs.pytest.org/en/stable/how-to/assert.html) (accessed 2026-12-11).
[^fixtures]: pytest documentation, [How to use fixtures](https://docs.pytest.org/en/stable/how-to/fixtures.html) (accessed 2026-12-11).
[^tmp]: pytest documentation, [How to use temporary directories and files in tests](https://docs.pytest.org/en/stable/how-to/tmp_path.html) (accessed 2026-12-11).
[^monkey]: pytest documentation, [How to monkeypatch/mock modules and environments](https://docs.pytest.org/en/stable/how-to/monkeypatch.html) (accessed 2026-12-11).
[^param]: pytest documentation, [How to parametrize fixtures and test functions](https://docs.pytest.org/en/stable/how-to/parametrize.html) (accessed 2026-12-11).
[^subtests]: pytest documentation, [How to use subtests](https://docs.pytest.org/en/stable/how-to/subtests.html) (accessed 2026-12-11).
[^marks]: pytest documentation, [How to mark test functions with attributes](https://docs.pytest.org/en/stable/how-to/mark.html) (accessed 2026-12-11).
[^skip]: pytest documentation, [How to use skip and xfail to deal with tests that cannot succeed](https://docs.pytest.org/en/stable/how-to/skipping.html) (accessed 2026-12-11).
[^usage]: pytest documentation, [How to invoke pytest](https://docs.pytest.org/en/stable/how-to/usage.html) (accessed 2026-12-11).
[^failures]: pytest documentation, [How to handle test failures](https://docs.pytest.org/en/stable/how-to/failures.html) (accessed 2026-12-11).
