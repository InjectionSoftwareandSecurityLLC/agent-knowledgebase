---
title: Errors and Logging in Python
summary: How exceptions propagate and chain, what to catch and what to let through, and how the logging module is meant to be used by libraries and by programs.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/python/async_code/SKILL.md
  - ../../../../skills/engineering/languages/python/project_conventions/SKILL.md
  - ../../../../skills/engineering/languages/python/script_or_cli/SKILL.md
  - ../../../../skills/engineering/languages/python/web_api/SKILL.md
external: []
last_verified: 2026-12-11
---

# Errors and Logging in Python

> **In short:** Python reports failure by raising exceptions, which travel up the call stack until something catches them. Catch the narrowest type you can handle, translate low-level errors into your own with `raise ... from`, and let the rest propagate. Use `with` or `finally` for cleanup. For output, use `logging`: libraries create loggers and never configure them, and only the program's entry point sets up handlers and levels.

## Exceptions travel

An exception unwinds the stack until a matching `except` is found. `finally` runs whether or not the `try` produced an exception, and if the exception was not handled it is re-raised after the `finally` clause has run.[^errors] The tutorial recommends `with` for objects that need releasing, such as files: the file is always closed, even if the body fails.[^errors]

All exceptions derive from `BaseException`. Programmers are encouraged to derive their own from `Exception` or a subclass, not from `BaseException`.[^exc] The reason to catch `Exception` rather than `BaseException` is that the latter also covers `KeyboardInterrupt`. The docs advise letting it end the program quickly, since catching it can leave a program in an inconsistent state.[^exc]

## Catch narrowly

A `try` block should wrap the one statement that can fail, and the `except` should name the type you can handle. A wide `except Exception:` that logs and carries on can hide bugs, such as a typo that raises `NameError`. There are two places where a wide catch is reasonable: at the top of a program or request handler, where the aim is to log the failure and report it cleanly, and around a plugin or callback you do not control.

## Chaining and translating

When you raise inside an `except` block, Python links the new exception to the one being handled through `__context__` automatically. Writing `raise new from original` sets `__cause__` explicitly. The default traceback shows both. `raise new from None` hides the old one in the display while leaving it in `__context__` for debugging.[^chain]

Translate at boundaries. A config loader that calls `int()` should not leak `ValueError` to its callers; it should raise its own error that says which setting was wrong, and keep the original as the cause.

<!-- check: run -->
```python
import logging
import sys

log = logging.getLogger(__name__)


class ConfigError(Exception):
    """The configuration file could not be used."""


def load_port(text: str) -> int:
    try:
        port = int(text)
    except ValueError as exc:
        raise ConfigError(f"port must be a number, got {text!r}") from exc
    if not 0 < port < 65536:
        raise ConfigError(f"port out of range: {port}")
    return port


def main() -> int:
    logging.basicConfig(
        stream=sys.stdout,
        level=logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )
    for raw in ["8080", "http", "70000"]:
        try:
            log.info("using port %d", load_port(raw))
        except ConfigError as err:
            log.error("bad config: %s (caused by %r)", err, err.__cause__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

<!-- check: output -->
```text
INFO __main__: using port 8080
ERROR __main__: bad config: port must be a number, got 'http' (caused by ValueError("invalid literal for int() with base 10: 'http'"))
ERROR __main__: bad config: port out of range: 70000 (caused by None)
```

## Notes and groups

Since Python 3.11, an exception can carry extra text added after it was caught: call `e.add_note("...")` and re-raise, and the notes appear in the traceback.[^errors] Python 3.11 also added `ExceptionGroup` and `except*`, for the case where several unrelated errors happened at once, as in concurrent tasks. `except*` picks out matching members of the group and lets the rest propagate.[^errors] [Concurrency](concurrency.md) shows where groups appear in practice.

<!-- check: run -->
```python
try:
    try:
        1 / 0
    except ZeroDivisionError as e:
        e.add_note("while computing the ratio")
        raise
except ZeroDivisionError as e:
    print(e.__notes__)

try:
    raise ExceptionGroup("batch", [ValueError("a"), TypeError("b")])
except* ValueError as eg:
    print("values", eg.exceptions)
except* TypeError as eg:
    print("types", eg.exceptions)
```

<!-- check: output -->
```text
['while computing the ratio']
values (ValueError('a'),)
types (TypeError('b'),)
```

Python 3.14 made the compiler warn (`SyntaxWarning`) when a `return`, `break` or `continue` leaves a `finally` block, because that silently discards any exception in flight.[^w314]

## Logging

`print` is fine for a program's real output. For diagnostic messages use `logging`, which separates three jobs: code *emits* records through loggers, handlers decide where records go, and levels decide which are kept. The default level is `WARNING`, so `INFO` and `DEBUG` messages do not appear until logging is configured.[^howto]

**Modules** create a logger once with `logging.getLogger(__name__)`. The how-to describes this as the idiomatic usage: most code just creates a module-level logger and uses it, leaving downstream code free to configure output.[^howto] Because `__name__` is the dotted module name, loggers form a hierarchy that matches the package.[^howto]

**Libraries** should not configure handlers. The how-to strongly advises adding no handler other than `NullHandler` to a library's loggers, because configuring handlers is the application's job. Without any configuration, warnings and above print to `stderr`, which the how-to calls the best default.[^howto-lib]

**Programs** configure logging once, in `main`, for example with `logging.basicConfig(level=..., format=...)`.[^howto]

**Pass arguments, don't format.** `log.info("using port %d", port)` merges the arguments into the message string with the string formatting operator, so the how-to writes variable data as extra arguments.[^howto] [^logger]

**Log a traceback with `log.exception("msg")`.** It logs at `ERROR` level with the exception information, and should only be called from an exception handler.[^logger]

## Log or raise, not both

A common mess is each layer catching an exception, logging it, and re-raising, so one failure produces five log lines. Pick one place to log: usually the place that finally handles the error. Lower layers raise with context; the top logs once.

## Traps

- **A bare `except:`** catches everything, including `KeyboardInterrupt`, which derives from `BaseException`. Use `except Exception:` at most.
- **`except ... pass`** hides failure. If you really mean to ignore one specific error, catch that type only and say why in a comment.
- **Losing the cause.** Raising a new exception inside `except` without `from` still chains implicitly, but `from exc` states the intent.
- **Configuring logging in a library** or at import time. It makes the application's choices fight with yours.
- **Calling `log.exception` outside a handler.** There is no exception to report.
- **Building the message with an f-string** when it carries data a log aggregator might group on: pass arguments instead.

[^errors]: Python documentation, [The Python Tutorial: Errors and Exceptions](https://docs.python.org/3/tutorial/errors.html) (accessed 2026-12-11).
[^exc]: Python documentation, [Built-in Exceptions](https://docs.python.org/3/library/exceptions.html) (accessed 2026-12-11).
[^chain]: Python documentation, [Built-in Exceptions](https://docs.python.org/3/library/exceptions.html#exception-context), exception context and cause (accessed 2026-12-11).
[^w314]: Python documentation, [What's new in Python 3.14](https://docs.python.org/3/whatsnew/3.14.html), "PEP 765: Control flow in finally blocks" (accessed 2026-12-11).
[^howto]: Python documentation, [Logging HOWTO](https://docs.python.org/3/howto/logging.html) (accessed 2026-12-11).
[^howto-lib]: Python documentation, [Logging HOWTO](https://docs.python.org/3/howto/logging.html#configuring-logging-for-a-library), "Configuring Logging for a Library" (accessed 2026-12-11).
[^logger]: Python documentation, [logging: Logging facility for Python](https://docs.python.org/3/library/logging.html), Logger objects (accessed 2026-12-11).
