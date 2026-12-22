---
title: Python Virtual Environments
summary: What a Python virtual environment is, why system Pythons increasingly refuse pip installs, and how pinning makes installs repeatable.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/python/package_project/SKILL.md
  - ../../../../skills/engineering/languages/python/project_conventions/SKILL.md
external: []
last_verified: 2026-12-06
---

# Python Virtual Environments

> **In short:** A virtual environment is a folder with its own set of installed packages, tied to one project. It's disposable: never committed, never moved, just recreated. System Pythons that follow PEP 668 refuse `pip install` outside one, and tools like uv require one by default. Pinning exact versions in `requirements.txt` makes the environment repeatable.

## What a venv is

The `venv` module creates "lightweight 'virtual environments', each with their own independent set of Python packages". The standard library docs describe one as:[^venv]

- "conventionally named `.venv` or `venv` in the project directory";
- "Not checked into source control systems such as Git";
- "Considered as disposable – it should be simple to delete and recreate it from scratch";
- "Not considered as movable or copyable". Installed scripts have the environment's absolute interpreter path in their shebang lines, so a moved environment breaks. Recreate it instead.

Creating one writes a `pyvenv.cfg` file recording which Python it came from.[^venv]

## Activation is optional

Activating (`source .venv/bin/activate`) just puts the environment's `bin` folder first on `PATH`. "You don't specifically *need* to activate a virtual environment", because you can call its interpreter directly, and installed scripts run without activation.[^venv] So in build scripts and docs, `.venv/bin/python tool.py` is the most explicit form: it can't silently use the wrong Python.

## Why system Pythons refuse pip

PEP 668 (Final) addresses "conflicts between OS package managers and Python-specific package management tools like pip": a system-wide pip install or uninstall can break software the operating system depends on. A distributor marks its Python with an `EXTERNALLY-MANAGED` file, and installers then refuse to install outside a virtual environment, with an error that suggests creating one. The escape hatch, `--break-system-packages`, is named to signal the risk.[^pep668] Inside a venv the restriction doesn't apply.

Newer tools go further. uv "requires using a virtual environment by default", looks for a `.venv` in the current or a parent directory, and ignores interpreters outside virtual environments unless given `--system`.[^uv]

## Repeatable installs

"Pinning refers to using the `==` operator to require the package to be a specific version."[^pip] `pip freeze` writes pinned versions of everything installed, which pins "not only the top-level packages, but also all of their transitive dependencies".[^pip] Two styles follow:

| Style | `requirements.txt` holds | Upside | Downside |
|---|---|---|---|
| Direct pins | Only the packages you use, pinned | Short, readable | Their dependencies can still drift |
| Full freeze | Everything `pip freeze` lists | Exactly repeatable | Long; harder to see what you actually chose |

pip can also check downloads against hashes, which "protects against a compromise of PyPI or the HTTPS certificate chain".[^pip] Lockfile tools (uv, pip-tools) automate the full-freeze style while keeping a short list of direct dependencies separately.

## In CI

A CI runner is created fresh for each job, so it already gives the isolation a venv provides. Installing pinned requirements straight into the runner's Python is common. If that Python is marked externally managed, create a venv there too.

## Further reading

- Python Packaging User Guide, *Externally Managed Environments*: the current specification that replaced PEP 668's text.
- uv documentation, *Using environments*.

## References

[^venv]: Python documentation, *venv — Creation of virtual environments*. https://docs.python.org/3/library/venv.html (accessed 2026-12-06).
[^pep668]: PEP 668, *Marking Python base environments as "externally managed"*. https://peps.python.org/pep-0668/ (accessed 2026-12-06).
[^uv]: Astral, *uv: Using Python environments*. https://docs.astral.sh/uv/pip/environments/ (accessed 2026-12-06).
[^pip]: pip documentation, *Repeatable Installs*. https://pip.pypa.io/en/stable/topics/repeatable-installs/ (accessed 2026-12-06).
