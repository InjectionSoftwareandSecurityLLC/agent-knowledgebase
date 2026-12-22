---
title: Python Versions and Support
summary: How often Python releases, how long each version is supported, and what the last few versions changed that affects everyday code.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/python/package_project/SKILL.md
  - ../../../../skills/engineering/languages/python/project_conventions/SKILL.md
external: []
last_verified: 2026-12-11
---

# Python Versions and Support

> **In short:** Python ships a new feature release every October and supports each one for five years: two of bug fixes, then three of security fixes only. In December 2026 that means 3.11 to 3.15 are supported and 3.10 and older are not. Pick a minimum version that is still supported, say it in `pyproject.toml`, and test the oldest and newest you claim.

## The release cycle

PEP 602 set an annual cadence: feature development of the next version starts as soon as the first beta of the current one is released, which gives a twelve-month gap between feature releases. Each version is maintained for five years. For the first two years it gets bug-fix releases about every other month, and for the next three it gets security fixes only, on an as-needed basis.[^pep602]

The developer guide keeps the live table. As read on 2026-12-11:[^status]

| Version | Status | First release | End of life |
|---|---|---|---|
| 3.15 | bugfix | 2026-10-09 | 2031-10 |
| 3.14 | bugfix | 2025-10-07 | 2030-10 |
| 3.13 | security | 2024-10-07 | 2029-10 |
| 3.12 | security | 2023-10-02 | 2028-10 |
| 3.11 | security | 2022-10-24 | 2027-10 |
| 3.10 | end-of-life | 2021-10-04 | 2026-10-01 |

"Security" status means no ordinary bug fixes. Code that needs a bug fixed upstream has to move to a newer version. The `main` branch is the future 3.16, and it is the only branch that accepts new features.[^status]

Two practical consequences follow. A library that supports every version from the oldest supported to the newest tests five interpreters, and the oldest drops out each October. An application has an easier job: it picks one version, upgrades once a year or so, and does not have to straddle differences.

## Declaring what you support

A project states the minimum version it supports with `requires-python` in `pyproject.toml`.[^requires] Raising the floor is a normal release-note item. Do it when the old version reaches end of life, not before, unless a feature you need forces it. The [packaging article](packaging_and_project_layout.md) covers where this field lives.

When code must behave differently across versions, branch on `sys.version_info`, which compares as a tuple. Type checkers understand the comparison and check each branch only for the matching target version.[^typing-version]

<!-- check: run -->
```python
import sys

if sys.version_info >= (3, 14):
    mode = "annotations are evaluated lazily"
else:
    mode = "annotations are evaluated when the def runs"

print(sys.version_info >= (3, 11), mode)
```

<!-- check: output -->
```text
True annotations are evaluated lazily
```

The output above comes from the 3.14 interpreter used to check this page. Behaviour specific to 3.15 below is taken from its release notes and has not been run here.

## What recent versions changed

This is a selection of changes that alter how everyday code is written or run, not a full list. Each version's "What's New" page is the full account.

**3.11** added exception groups and `except*` for raising and handling several unrelated errors together, and `tomllib` for reading TOML.[^w311]

**3.12** added the compact generic syntax (`class Box[T]:` and the `type` statement) and lifted restrictions on what an f-string may contain.[^w312]

**3.13** added experimental support for running with the global interpreter lock turned off, and a basic experimental JIT compiler. It also removed the 19 "dead battery" modules listed in PEP 594.[^w313]

**3.14** is where several long-running efforts landed:[^w314]

- Annotations are no longer evaluated when a function or class is defined. They are stored and evaluated when needed, so forward references no longer need quotes. The new `annotationlib` module reads them in value, forward-reference or string form.
- Template strings (t-strings), a literal form for custom string processing.
- `except` and `except*` may list several exception types without brackets.
- A `return`, `break` or `continue` that leaves a `finally` block now produces a `SyntaxWarning`.
- A `compression.zstd` module for Zstandard.
- Free-threaded Python is officially supported, though still optional. Whether it becomes the default is described as undecided.

**3.15** (current) lists these as its biggest changes:[^w315]

- Explicit lazy imports: `lazy import json` defers loading until first use. They are allowed only at module scope.
- A built-in immutable `frozendict` type and a built-in `sentinel` type.
- UTF-8 as the default text encoding, whatever the system locale says.
- Unpacking inside comprehensions and generator expressions.
- A new `profiling` package, including the Tachyon sampling profiler.
- A stable ABI for free-threaded builds.

The UTF-8 change is the one most likely to alter a program silently. `open("notes.txt")` with no `encoding` argument now reads UTF-8 even on a system whose locale says otherwise. The release notes advise always passing `encoding` explicitly for compatibility across versions, and describe `-X utf8=0` as the way to keep the old behaviour.[^w315] See [files, subprocesses and text](files_subprocesses_and_text.md).

## Traps

- **Testing only the newest version.** A library claiming `>=3.11` that is only ever run on 3.15 can break on 3.11 without anyone noticing. Run the oldest version you claim in CI.
- **Starting a project on an old version.** In the table above, a project begun today on 3.11 faces its end of life in October 2027. Starting on a bugfix-status version buys the longest runway before a forced upgrade.
- **Using a new feature without raising the floor.** `lazy import json` is a `SyntaxError` on 3.14. A type checker or linter configured with the right target version catches this; see [type hints](type_hints.md).
- **Assuming the system Python is yours.** Operating systems ship their own version and upgrade on their own schedule. A project-local environment pins the interpreter the project actually uses, as described in [Python Virtual Environments](python_virtual_environments.md).

[^pep602]: Łukasz Langa, [PEP 602: Annual Release Cycle for Python](https://peps.python.org/pep-0602/), "2 years of full support, 3 more years of security fixes" (accessed 2026-12-11).
[^status]: Python Developer's Guide, [Status of Python versions](https://devguide.python.org/versions/) (accessed 2026-12-11).
[^requires]: Python Packaging User Guide, [Writing your pyproject.toml](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/), "requires-python" (accessed 2026-12-11).
[^typing-version]: Python typing documentation, [Type checker behaviour: version and platform checks](https://typing.python.org/en/latest/spec/directives.html#version-and-platform-checks) (accessed 2026-12-11).
[^w311]: Python documentation, [What's new in Python 3.11](https://docs.python.org/3/whatsnew/3.11.html) (accessed 2026-12-11).
[^w312]: Python documentation, [What's new in Python 3.12](https://docs.python.org/3/whatsnew/3.12.html) (accessed 2026-12-11).
[^w313]: Python documentation, [What's new in Python 3.13](https://docs.python.org/3/whatsnew/3.13.html) (accessed 2026-12-11).
[^w314]: Python documentation, [What's new in Python 3.14](https://docs.python.org/3/whatsnew/3.14.html) (accessed 2026-12-11).
[^w315]: Python documentation, [What's new in Python 3.15](https://docs.python.org/3/whatsnew/3.15.html) (accessed 2026-12-11).
