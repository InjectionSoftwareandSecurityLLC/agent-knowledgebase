---
title: Command-Line Programs in Python
summary: How to structure a Python program that runs from a shell, parse its arguments with argparse, report errors with exit codes and stderr, and install it as a command.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/python/package_project/SKILL.md
  - ../../../../skills/engineering/languages/python/script_or_cli/SKILL.md
external: []
last_verified: 2026-12-11
---

# Command-Line Programs in Python

> **In short:** Put the work in functions and give the program a `main()` that returns an exit status, called as `sys.exit(main())` under an `if __name__ == "__main__":` guard. Parse arguments with `argparse`, which handles `--help` and bad input for you. Send results to stdout and diagnostics to stderr, and return non-zero when something failed. Take `argv` as a parameter so tests can call `main` without a subprocess.

## The shape of a program

The `__main__` documentation recommends a small, standard layout: a function named `main` that encapsulates the program's behaviour and returns an exit status, then `if __name__ == '__main__': sys.exit(main())`. The guard means the code runs only when the file is executed, and not when another module imports it.[^main] Without that structure, variables at module level become global to the whole module, and importing the file runs the program.[^main]

`sys.exit(arg)` raises `SystemExit`. An integer is the exit status, with zero meaning success. Passing a string prints it to stderr and exits with status 1, which makes `sys.exit("message")` a quick way to quit with an error.[^sys]

## Parsing arguments

`argparse` builds the parser from a description of the arguments, generates `--help`, and rejects bad input. When it finds an error such as a wrong type or a missing argument, it prints a usage message with the error to stderr and exits with status 2.[^argparse-error]

<!-- check: run -->
```python
import argparse
import sys
from collections.abc import Sequence


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="greet", description="Greet people.")
    parser.add_argument("names", nargs="+", help="who to greet")
    parser.add_argument("-n", "--times", type=int, default=1, help="repeat count")
    parser.add_argument("--shout", action="store_true", help="upper-case the output")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.times < 1:
        print("greet: --times must be at least 1", file=sys.stderr)
        return 2
    for name in args.names:
        line = f"hello {name}"
        for _ in range(args.times):
            print(line.upper() if args.shout else line)
    return 0


if __name__ == "__main__":
    status = main(["ada", "grace", "--times", "2", "--shout"])
    print("status", status)
    sys.exit(status)
```

<!-- check: output -->
```text
HELLO ADA
HELLO ADA
HELLO GRACE
HELLO GRACE
status 0
```

For the demonstration the guard passes a fixed list. In a real program it is just `sys.exit(main())`, and `parse_args(None)` reads `sys.argv`. Taking `argv` as a parameter is what lets a test call `main(["--times", "0", "x"])` and check the returned status, without starting a process.

Run as a real program with a bad count, the behaviours look like this (checked on Python 3.14):

<!-- check: skip: shell session, not runnable here -->
```text
$ python greet.py
usage: greet [-h] [-n TIMES] [--shout] names [names ...]
greet: error: the following arguments are required: names
$ echo $?
2
$ python greet.py x -n abc
greet: error: argument -n/--times: invalid int value: 'abc'
```

## Subcommands

Programs that do several things use subparsers: `parser.add_subparsers(dest="command", required=True)` returns an object that adds one parser per subcommand, such as `tool build` and `tool test`.[^subcmds] Give each subcommand its own function and dispatch on the chosen one, instead of a long `if` chain in `main`. Python 3.14 added `suggest_on_error` and `color` options to `ArgumentParser`.[^argparse]

## Output and exit codes

- **stdout is for the program's result,** so that another program can read it through a pipe. **stderr is for messages to the person:** progress, warnings, errors.
- **Exit status 0 means success.** Anything else means failure. `argparse` uses 2 for usage errors, so use another code, such as 1, for runtime failures, to tell them apart.
- **Catch expected errors in `main`** (a missing file, a bad config), print one clear line to stderr, and return non-zero. Let unexpected ones produce a traceback. See [Errors and Logging](errors_and_logging.md).
- **A closed pipe.** If the reader closes early (`prog | head`), Python raises `BrokenPipeError`. The `signal` documentation shows wrapping the entry point to catch it.[^signal]
- **Read from stdin when no file is given** for tools meant to sit in pipelines,.

## Installing a command

For a script you run by path, a shebang line (`#!/usr/bin/env python3`) and `chmod +x` are enough, but it then uses whichever Python is first on `PATH`. For a project in a venv, installing the package gives a real command. Declare it in `pyproject.toml`:

```toml
[project.scripts]
greet = "greet.cli:main"
```

Installing the project creates a `greet` executable that calls `main` in `greet.cli`.[^scripts] The generated wrapper calls `sys.exit()` with the function's return value, which is one more reason `main()` should return an int. [Packaging and Project Layout](packaging_and_project_layout.md) covers the rest.

`python -m package` runs a package's `__main__.py`. The docs say the file is typically kept short and imports the functions to execute from other modules.[^main]

## Traps

- **Work at import time.** Code outside functions and the guard runs on import, including in tests.
- **Calling `sys.exit()` deep in library code.** Raise an exception and let `main` decide the exit code.
- **Reading `sys.argv` by hand** for anything beyond one argument. You lose help text and error handling.
- **Printing errors to stdout.** They end up in the next program's input.
- **Encoding.** Output goes through the stream's encoding. See [Files, Subprocesses and Text](files_subprocesses_and_text.md).

[^main]: Python documentation, [`__main__`: Top-level code environment](https://docs.python.org/3/library/__main__.html) (accessed 2026-12-11).
[^sys]: Python documentation, [sys: System-specific parameters and functions](https://docs.python.org/3/library/sys.html#sys.exit), `sys.exit` (accessed 2026-12-11).
[^argparse-error]: Python documentation, [argparse: Parser for command-line options, arguments and subcommands](https://docs.python.org/3/library/argparse.html#argparse.ArgumentParser.error), `ArgumentParser.error` (accessed 2026-12-11).
[^subcmds]: Python documentation, [argparse: Sub-commands](https://docs.python.org/3/library/argparse.html#sub-commands) (accessed 2026-12-11).
[^argparse]: Python documentation, [argparse](https://docs.python.org/3/library/argparse.html#argumentparser-objects), "ArgumentParser objects" (accessed 2026-12-11).
[^signal]: Python documentation, [signal: Set handlers for asynchronous events](https://docs.python.org/3/library/signal.html), "Note on SIGPIPE" (accessed 2026-12-11).
[^scripts]: Python Packaging User Guide, [Writing your pyproject.toml](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/), "Creating executable scripts" (accessed 2026-12-11).
