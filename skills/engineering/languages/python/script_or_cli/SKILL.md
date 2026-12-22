---
name: script_or_cli
description: >
  Write a Python script or command-line tool: structure, argument parsing,
  exit codes, text encoding, file writes, subprocesses and logging. Use when
  creating or changing a Python script, a CLI, or a build helper written in Python.
sensitivity: public
wiki:
  - ../../../../../wiki/engineering/languages/python/command_line_programs.md
  - ../../../../../wiki/engineering/languages/python/files_subprocesses_and_text.md
  - ../../../../../wiki/engineering/languages/python/errors_and_logging.md
  - ../../../../../wiki/engineering/languages/python/data_model_and_iteration.md
  - ../../../../../wiki/engineering/languages/python/performance_and_profiling.md
external: []
---

# Python Script or CLI

**Use this when:** writing or changing a Python script or command-line tool. Scope: universal. The environment rules in [project_conventions](../project_conventions/SKILL.md) come first.

## Rules
- **Shape:** logic in functions; `def main(argv: Sequence[str] | None = None) -> int`; end the file with `if __name__ == "__main__": sys.exit(main())`. Nothing runs at import time.
- **Arguments:** `argparse` for anything beyond one positional argument. Never parse `sys.argv` by hand. Give every option a `help=` string.
- **Exit codes:** 0 success; 2 is argparse's usage-error code; use 1 for runtime failures. Library code raises, and only `main` decides the exit code.
- **Streams:** results to stdout, diagnostics and errors to stderr (`print(..., file=sys.stderr)`).
- **Expected failures** (missing file, bad config): catch in `main`, print one line to stderr, return 1. Unexpected ones keep their traceback. Never a bare `except:`.
- **Text:** pass `encoding="utf-8"` to every `open()`, `read_text()`, `write_text()`, and to `subprocess.run(..., text=True)`.
- **Paths:** `pathlib.Path`, not string concatenation. A name from outside is checked with `resolve()` and `is_relative_to()` before use.
- **Writing files:** write `<name>.tmp` in the same directory, then `os.replace()` it onto the target.
- **Subprocesses:** `subprocess.run([...], check=True, timeout=N)` with a list. No `shell=True` with any variable data. Run Python as `[sys.executable, ...]`.
- **Logging:** `log = logging.getLogger(__name__)` per module; `logging.basicConfig(...)` only in `main`; pass values as arguments (`log.info("port %d", port)`).
- **Defaults:** `None` plus a check, never a list or dict as a default argument value.
- **Dependencies:** a script using only the standard library may run with plain `python3` (say so in its header). Any third-party import means a project `.venv`.

## Steps
1. Write the file with the shape above. Mark it `#!/usr/bin/env python3` only if it is meant to be run directly.
2. Run `.venv/bin/python script.py --help`, then once with a bad argument: usage goes to stderr and the exit status is 2 (`echo $?`).
3. Run `.venv/bin/ruff check .` and `.venv/bin/ruff format --check .` if ruff is in the project.
4. If the script has logic worth testing, put it in functions and call `main([...])` from a pytest test (see [testing](../testing/SKILL.md)).

## Decisions
- If the tool grows past one file or must be installed as a command → use [package_project](../package_project/SKILL.md).
- If it waits on many network calls → use [async_code](../async_code/SKILL.md).
- If it is slow → profile first (`.venv/bin/python -m cProfile -s cumulative script.py`) and change one thing at a time.
- If the project already has its own CLI style → follow it.
- If unsure → grill the maintainer.
