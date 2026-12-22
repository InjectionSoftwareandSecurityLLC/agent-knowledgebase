---
name: makefile
description: >
  Write a small, correct Makefile for a C project: variables, automatic header
  dependencies, standard targets, and the flags to compile with. Use when a C
  project needs a build and a heavier build system isn't warranted.
sensitivity: public
wiki:
  - ../../../../../wiki/engineering/languages/c/build_systems.md
  - ../../../../../wiki/engineering/languages/c/hardening_flags.md
external: []
---

# C Makefile

**Use this when:** a C project needs a build front door and Make is enough (a CMake setup is its own choice; see [build systems](../../../../../wiki/engineering/languages/c/build_systems.md)).

## Rules
- **Declare the toolchain as variables:** `CC`, `CFLAGS`, `LDFLAGS`, overridable from the command line (`?=` for defaults).
- **`CFLAGS` names the standard, warnings and (for release) hardening:** e.g. `-std=c23 -Wall -Wextra -O2 -g`.
- **Generate header dependencies automatically** with `-MMD -MP` and `-include $(OBJ:.o=.d)`, so changing a header rebuilds what includes it. Hand-written dependency lists go stale.
- **Phony targets are declared:** `.PHONY: all clean test`.
- **`clean` removes only build output**, never source; prefer a `build/` directory it can delete.
- **No recursive make across directories** unless the project truly needs it; one Makefile that knows all sources is simpler and correct.

## Steps
1. Provide at least `all` (build), `clean`, and `test`.
2. Compile each `.c` to `.o` with `-MMD -MP`; link the objects into the target.
3. `-include` the generated `.d` files so edits to headers trigger rebuilds.
4. Keep a `debug` path (`-O0 -g -fsanitize=address,undefined`) and a `release` path (`-O2` + hardening), selected by a variable.

## Decisions
- If the project grows many targets, platforms or generated files → consider CMake ([build systems](../../../../../wiki/engineering/languages/c/build_systems.md)).
- If a build step isn't a file (format, lint) → make it `.PHONY`, not a file rule.
- If unsure → grill the maintainer.
