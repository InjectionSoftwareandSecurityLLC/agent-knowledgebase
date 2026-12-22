---
title: Packaging and Project Layout
summary: How a Python project describes itself in pyproject.toml, what wheels and entry points are, when to use a src layout, and how pip and uv fit in.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/python/package_project/SKILL.md
  - ../../../../skills/engineering/languages/python/project_conventions/SKILL.md
external: []
last_verified: 2026-12-11
---

# Packaging and Project Layout

> **In short:** `pyproject.toml` is the one file that describes a Python project: which build backend turns it into a package, what it is called, which Python and which dependencies it needs, and which commands it installs. A wheel is the built form that installers unpack. Put importable code under `src/` when you will build and publish it. For a script or an internal tool that is never built, `pyproject.toml` can be skipped and a pinned `requirements.txt` is enough.

## What `pyproject.toml` holds

The file has up to four tables.[^pyproject]

| Table | Holds |
|---|---|
| `[build-system]` | Which build backend builds the project, and what it needs installed to do so |
| `[project]` | Name, version, Python floor, dependencies, entry points: the metadata |
| `[dependency-groups]` | Dependencies for development tasks such as tests and linting, never shipped to users |
| `[tool.*]` | Settings for individual tools (ruff, pytest, mypy and so on) |

The guide says `[build-system]` should always be present, whichever backend you use.[^pyproject] Tools such as pip and `build` do not convert sources into a package themselves. That job belongs to the build backend, for example hatchling or setuptools, and the `build-backend` key names it.[^pyproject]

Dependencies come in three kinds, and keeping them apart matters:

- `dependencies` in `[project]` are what the code needs at run time.
- `[project.optional-dependencies]` ("extras") are for features a user may or may not want, such as a `gui` extra. The package should remain usable without them.[^pyproject]
- `[dependency-groups]` are for the people working on the project, not the people installing it.[^pyproject]

`requires-python` states the minimum Python version supported.[^pyproject] See [Python Versions and Support](versions_and_support.md) for choosing it.

## Abstract and pinned requirements

The packaging guide draws a line that explains most confusion about `requirements.txt`. A library's declared dependencies are "abstract": names and version ranges, with no say over which index supplies them. A requirements file can be "concrete", tied to particular sources and exact versions.[^abstract] A library wants wide ranges so it fits into other people's environments. An application wants exact versions so every install is the same. Both are right for their own job.

This is why a project can have `dependencies = ["httpx>=0.27"]` in `pyproject.toml` and an exactly pinned `requirements.txt` beside it. The first says what the code is compatible with, and the second says what was tested. A requirements file of pinned versions can be generated with `pip freeze`, which pins the top-level packages and all their transitive dependencies too.[^repeat] If you also want protection against a tampered or replaced download, pip's hash-checking mode (`--require-hashes`) checks each file against a hash you recorded.[^hashes]

## Lockfiles, uv and pip

Two ecosystems of tools exist and both are current.

**pip with a venv** is what the [virtual environments article](python_virtual_environments.md) describes: `python3 -m venv .venv`, `.venv/bin/pip install -r requirements.txt`. It is available everywhere Python is.

**uv** manages the project, the environment and a lockfile together. It creates `uv.lock` next to `pyproject.toml`, a cross-platform file covering all operating systems and architectures the project could run on. The file is managed by uv and should not be edited by hand, and its format is specific to uv.[^uvlayout] uv keeps a persistent environment in `.venv` next to `pyproject.toml`, and recommends not committing it.[^uvlayout] `uv run` locks and syncs the project before running a command. `uv run --locked` raises an error instead of updating a stale lockfile, and `--frozen` uses the lockfile without checking that it is current.[^uvsync] `uv sync` removes packages that are not part of the project by default (an "exact" sync).[^uvsync] There is also a `uv pip` interface that follows pip's commands, though uv says it is not an exact clone.[^uvpip]

There is also a tool-neutral lock format, `pylock.toml`, defined to enable reproducible installation. It began as PEP 751.[^pylock] uv can export to it, but keeps `uv.lock` for its own project commands.[^uvlayout]

A simple default is a project-local `.venv` with an exactly pinned `requirements.txt`. uv and lockfiles are options for projects that want automatic locking and syncing.

## Layout: flat or src

In the **flat layout** the importable package sits at the project root beside `pyproject.toml`. In the **src layout** it moves under `src/`.[^src]

<!-- check: skip: directory layout, not code -->
```text
greeter/
├── pyproject.toml
├── src/
│   └── greeter/
│       ├── __init__.py
│       └── cli.py
└── tests/
    └── test_cli.py
```

The packaging guide lists what the choice changes:[^src]

- With `src/`, the project must be installed to run its code, so development usually uses an editable install and testing uses a regular one.
- Because Python puts the current directory first on the import path, a flat layout can import your in-development copy when you meant the installed one. That can hide a mistake where files are left out of the built distribution. `src/` avoids this.
- In an editable install, `src/` ensures only files meant to be importable are importable.

The cost is the extra install step. For a single-file tool or a script collection that is never packaged, it is fair to skip all of this.

## A complete small example

A minimal `pyproject.toml` for the layout above, using hatchling as the backend:

<!-- check: run -->
```python
import tomllib

text = """
[build-system]
requires = ["hatchling >= 1.26"]
build-backend = "hatchling.build"

[project]
name = "greeter"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = []

[project.scripts]
greeter = "greeter.cli:main"
"""

data = tomllib.loads(text)
print(data["project"]["scripts"])
```

<!-- check: output -->
```text
{'greeter': 'greeter.cli:main'}
```

The `[project.scripts]` table installs a command named `greeter` that calls `main` in `greeter.cli`.[^pyproject] Building the project with `python3 -m build` produces both a source distribution and a wheel in `dist/`, with a file name such as `greeter-0.1.0-py3-none-any.whl`.[^tutorial] A wheel is a ZIP-format archive with the `.whl` extension, and it can be installed by unpacking it.[^wheel] Installing it into a venv puts a `greeter` command in the venv's `bin/` folder.

I ran exactly this project with hatchling on Python 3.14: `pip install .` in a fresh venv created `.venv/bin/greeter`, and `python -m build` wrote both files.

## Traps

- **Running tests from the project root against a flat layout** can pass while the built package is broken, as described above.
- **Pinning in a library's `dependencies`.** Exact pins there make the library hard to combine with others. Pin in the application's requirements or lock file.
- **Leaving out `[build-system]`.** The guide says it should always be present, whichever backend you use.
- **Editing `uv.lock` by hand.** Run `uv lock` instead.
- **Committing `.venv/`.** It is disposable and tied to one machine.

[^pyproject]: Python Packaging User Guide, [Writing your pyproject.toml](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/) (accessed 2026-12-11).
[^abstract]: Python Packaging User Guide, [install_requires vs requirements files](https://packaging.python.org/en/latest/discussions/install-requires-vs-requirements/) (accessed 2026-12-11).
[^repeat]: pip documentation, [Repeatable Installs](https://pip.pypa.io/en/stable/topics/repeatable-installs/), "Pinning the package versions" (accessed 2026-12-11).
[^hashes]: pip documentation, [Secure installs](https://pip.pypa.io/en/stable/topics/secure-installs/), "Hash-checking Mode" (accessed 2026-12-11).
[^uvlayout]: Astral, [Project layout, uv documentation](https://docs.astral.sh/uv/concepts/projects/layout/), "The lockfile" and "The project environment" (accessed 2026-12-11).
[^uvsync]: Astral, [Locking and syncing, uv documentation](https://docs.astral.sh/uv/concepts/projects/sync/) (accessed 2026-12-11).
[^uvpip]: Astral, [Compatibility with pip, uv documentation](https://docs.astral.sh/uv/pip/compatibility/) (accessed 2026-12-11).
[^pylock]: Python Packaging User Guide, [pylock.toml Specification](https://packaging.python.org/en/latest/specifications/pylock-toml/) (accessed 2026-12-11).
[^src]: Python Packaging User Guide, [src layout vs flat layout](https://packaging.python.org/en/latest/discussions/src-layout-vs-flat-layout/) (accessed 2026-12-11).
[^tutorial]: Python Packaging User Guide, [Packaging Python Projects](https://packaging.python.org/en/latest/tutorials/packaging-projects/) (accessed 2026-12-11).
[^wheel]: Python Packaging User Guide, [Binary distribution format](https://packaging.python.org/en/latest/specifications/binary-distribution-format/) (accessed 2026-12-11).
