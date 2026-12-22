---
title: Type Hints and Static Checking
summary: What Python type hints do and don't do, how a checker such as mypy uses them, how strict to be, and where ruff fits.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/python/typing_and_linting/SKILL.md
  - ../../../../skills/engineering/languages/python/web_api/SKILL.md
external: []
last_verified: 2026-12-11
---

# Type Hints and Static Checking

> **In short:** Type hints are annotations that Python stores and otherwise ignores. A separate tool, a type checker such as mypy, reads them and reports mismatches before the program runs. Adopt them gradually. Function bodies without any annotations are not checked at all by default, so a project that wants real coverage turns on stricter flags. Ruff is a different tool: a linter and formatter that finds style and correctness problems but does not do type inference.

## What a hint is

The typing documentation says the runtime does not enforce function and variable annotations. They are used by third-party tools such as type checkers and IDEs.[^typing] The program below has a bug a checker would find, and Python runs it without complaint.

<!-- check: run -->
```python
from dataclasses import dataclass
from typing import Protocol


@dataclass
class User:
    name: str
    email: str | None = None


class Notifier(Protocol):
    def send(self, to: str, body: str) -> None: ...


class ConsoleNotifier:
    def send(self, to: str, body: str) -> None:
        print(f"to {to}: {body}")


def welcome(user: User, notifier: Notifier) -> None:
    notifier.send(user.email, f"hi {user.name}")


def first[T](items: list[T]) -> T:
    return items[0]


welcome(User("ada"), ConsoleNotifier())
n: int = first(["a"])
```

<!-- check: output -->
```text
to None: hi ada
```

The generic function `first[T]` uses the compact type-parameter syntax from Python 3.12. Running mypy 2.4.1 on the same file reports both mistakes:

```text
users.py:21: error: Argument 1 to "send" of "Notifier" has incompatible type "str | None"; expected "str"  [arg-type]
users.py:29: error: Incompatible types in assignment (expression has type "str", variable has type "int")  [assignment]
Found 2 errors in 1 file (checked 1 source file)
```

The first error is the useful kind. `email` may be `None`, and the code sent it anyway. mypy's docs describe `T | None` (or `Optional[T]`) as the way to say a value may be `None`, and the checker then makes you handle that case.[^kinds] Python 3.10 made `X | None` and `Optional[X]` equivalent.[^typing-optional]

## Structural and nominal types

`ConsoleNotifier` never mentions `Notifier`, yet it is accepted where one is expected. A `Protocol` describes the methods an object must have, and any class with matching methods satisfies it. The typing specification calls this structural assignability.[^proto] A normal class base is nominal: the type must say it inherits. Protocols suit code that takes anything with a `.send` method, or anything file-like,, and they keep modules from importing each other's classes just to name a type.

## Gradual adoption and what isn't checked

mypy is designed for gradual typing: you add annotations at your own pace, and it is fine to leave some modules unannotated.[^existing] The catch is in how that is implemented. A function with no annotations at all is treated as dynamically typed, and mypy does not check its body.[^dynamic] The `--check-untyped-defs` flag turns checking on for such bodies.[^cli] The difference, with mypy 2.4.1:

<!-- check: skip: static checker output, not Python run -->
```text
$ cat u3.py
def bad():
    return 1 + "a"
$ python -m mypy u3.py
Success: no issues found in 1 source file
$ python -m mypy --check-untyped-defs u3.py
u3.py:2: error: Unsupported operand types for + ("int" and "str")  [operator]
Found 1 error in 1 file (checked 1 source file)
```

A "Success" from a checker on a mostly unannotated codebase therefore says little. The mypy docs suggest working towards passing `mypy --strict`, a bundle of flags that includes `--check-untyped-defs` and the flags that disallow untyped definitions.[^existing][^cli] A pragmatic path is to add annotations to new and changed code, turn on `--check-untyped-defs`, then raise strictness module by module.

Annotating a value as `Any` switches checking off for it. mypy lets you do essentially anything with an `Any` value, including assigning it to a variable of any type.[^any] Prefer `object` when a value can be anything but must be checked before use, and `Any` only at real boundaries such as parsed JSON.

## Configuration

mypy reads `[tool.mypy]` from `pyproject.toml`.[^config] Putting settings there keeps the whole project's tool configuration in one file. Typical settings are the Python version, `strict = true` or individual flags, and per-module overrides for third-party code.

When a third-party library has no types, mypy reports that it was installed without stubs or a `py.typed` marker.[^running] A library that ships types declares it by including a marker file named `py.typed` in the package.[^distrib] If you publish a typed library, include it and make sure the build puts it in the wheel.

To silence one line, use `# type: ignore` with the specific error code in brackets, so the comment hides only that error.[^common]

## Annotations at runtime

Before Python 3.14, an annotation was evaluated when the `def` or `class` statement ran, so a forward reference needed quotes or `from __future__ import annotations`. From 3.14, annotations are stored and evaluated only when needed, and forward references need no quotes. The `annotationlib` module can read them as values, as forward references or as strings.[^w314] Names imported only under `if TYPE_CHECKING:` do not exist at runtime, so code that inspects annotations (some frameworks do) can fail with `NameError` on them.[^typing-tc]

## Where ruff fits

Ruff is a linter and formatter.[^ruff] `ruff check` reports rule violations and `ruff check --fix` applies fixes. Ruff separates fixes into safe ones, which keep a program's meaning, and unsafe ones, which could change behaviour or remove comments. It applies only safe fixes unless you pass `--unsafe-fixes`.[^fix] `ruff format` is designed as a drop-in replacement for Black.[^fmt] Ruff's `target-version` setting says which Python version to assume. If your `pyproject.toml` already has `project.requires-python`, the docs recommend using that, since other tools respect it too.[^target]

Ruff and mypy complement each other. Ruff catches unused imports, undefined names and style issues quickly. mypy catches type mismatches. Neither replaces tests.

## Traps

- **Believing hints are checked at runtime.** They are not. Validation of external input needs real code, or a library built for it.
- **`Any` creep.** Each `Any` quietly turns checking off downstream of it.
- **A bare `# type: ignore`.** It hides every error on the line, including ones added later. Name the code.
- **Unannotated bodies.** See above: enable `--check-untyped-defs`.
- **Running the checker on a different Python than production.** Set the target version, so version-specific code paths are checked against the right standard library.

[^typing]: Python documentation, [typing: Support for type hints](https://docs.python.org/3/library/typing.html) (accessed 2026-12-11).
[^typing-optional]: Python documentation, [typing: Optional](https://docs.python.org/3/library/typing.html#typing.Optional) (accessed 2026-12-11).
[^typing-tc]: Python documentation, [typing: TYPE_CHECKING](https://docs.python.org/3/library/typing.html#typing.TYPE_CHECKING) (accessed 2026-12-11).
[^kinds]: mypy documentation, [Kinds of types](https://mypy.readthedocs.io/en/stable/kinds_of_types.html), "Optional types and the None type" (accessed 2026-12-11).
[^proto]: Python typing documentation, [Protocols](https://typing.python.org/en/latest/spec/protocol.html) (accessed 2026-12-11).
[^existing]: mypy documentation, [Using mypy with an existing codebase](https://mypy.readthedocs.io/en/stable/existing_code.html) (accessed 2026-12-11).
[^dynamic]: mypy documentation, [Dynamically typed code](https://mypy.readthedocs.io/en/stable/dynamic_typing.html) (accessed 2026-12-11).
[^cli]: mypy documentation, [The mypy command line](https://mypy.readthedocs.io/en/stable/command_line.html) (accessed 2026-12-11).
[^any]: mypy documentation, [Dynamically typed code](https://mypy.readthedocs.io/en/stable/dynamic_typing.html), "Any vs. object" (accessed 2026-12-11).
[^config]: mypy documentation, [The mypy configuration file](https://mypy.readthedocs.io/en/stable/config_file.html), "Using a pyproject.toml file" (accessed 2026-12-11).
[^running]: mypy documentation, [Running mypy and managing imports](https://mypy.readthedocs.io/en/stable/running_mypy.html) (accessed 2026-12-11).
[^distrib]: Python typing documentation, [Distributing type information](https://typing.python.org/en/latest/spec/distributing.html) (accessed 2026-12-11).
[^common]: mypy documentation, [Error codes](https://mypy.readthedocs.io/en/stable/error_codes.html), "Silencing errors based on error codes" (accessed 2026-12-11).
[^w314]: Python documentation, [What's new in Python 3.14](https://docs.python.org/3/whatsnew/3.14.html) (accessed 2026-12-11).
[^ruff]: Astral, [Ruff documentation](https://docs.astral.sh/ruff/) (accessed 2026-12-11).
[^fix]: Astral, [The Ruff Linter](https://docs.astral.sh/ruff/linter/), "Fixes" and "Fix safety" (accessed 2026-12-11).
[^fmt]: Astral, [The Ruff Formatter](https://docs.astral.sh/ruff/formatter/) (accessed 2026-12-11).
[^target]: Astral, [Settings: target-version](https://docs.astral.sh/ruff/settings/#target-version) (accessed 2026-12-11).
