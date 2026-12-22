---
name: project_conventions
description: >
  Conventions for C in any project: standard, layout, the build and warning
  flags to compile with, and the checks to run before calling C work done.
  Use whenever C is written, reviewed, or added to a project.
sensitivity: public
wiki:
  - ../../../../../wiki/engineering/languages/c/compilation_and_linking.md
  - ../../../../../wiki/engineering/languages/c/c_standards_c99_to_c23.md
  - ../../../../../wiki/engineering/languages/c/hardening_flags.md
  - ../../../../../wiki/engineering/languages/c/error_handling_and_cleanup.md
external: []
---

# C Project Conventions

**Use this when:** any C is written or changed. Scope: universal, but an existing project's own standard, layout and flags win.

## Rules
- **Pick one C standard per project and set it:** `-std=c23` for new code (`c17`/`c11` where the toolchain is older), not the compiler's default. Say it in the build, not just in your head.
- **Always build with warnings on and clean:** `-Wall -Wextra`, and treat them as errors in development (`-Werror`, or selective `-Werror=` in shipped source).
- **One translation unit per topic:** `thing.c` with a matching `thing.h` that declares only its public surface. Everything not in the header is `static`.
- **Headers are self-contained and guarded:** each `.h` compiles alone, includes what it uses, and has `#pragma once` or an include guard.
- **Own every allocation:** one owner frees each block, on every path; release with a single exit (`goto cleanup`) rather than freeing on each early return.
- **Check every call that can fail** (allocation, I/O, system calls) at the call site. Mark results that must be used `[[nodiscard]]`.
- **No undefined behaviour on purpose:** no signed overflow, no reads of uninitialised memory, no aliasing violations. The sanitizers decide, not opinion.
- **Keep it portable or isolate what isn't:** platform-specific calls go behind one function per platform, not scattered through the code.

## Steps
1. New project: a `Makefile` ([makefile](../makefile/SKILL.md)) with `CC`, `CFLAGS` (standard + warnings + hardening), `all`, `clean`, `test`.
2. While writing: build at `-O0 -g` or `-Og -g`; keep the build warning-free.
3. Before committing: build clean; run the tests under AddressSanitizer and UBSan (`-fsanitize=address,undefined`); run a leak check.
4. Before a release: add the [hardening flags](../../../../../wiki/engineering/languages/c/hardening_flags.md); build and test at `-O2`.

## Decisions
- If a project sets its own standard or flags → follow them; raise a change to them on its own.
- If a dependency forces an older standard → match it, and note why.
- If a platform lacks a feature (C11 threads on macOS) → use the portable alternative (pthreads) behind one interface.
- If unsure → grill the maintainer.
