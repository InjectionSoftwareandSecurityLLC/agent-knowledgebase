---
name: debug_native
description: >
  Find the cause of a crash, wrong result or leak in a compiled C program
  with a debugger, the memory detectors, core dumps and syscall tracing.
  Use when a native program misbehaves and the cause isn't obvious from the code.
sensitivity: public
wiki:
  - ../../../../../wiki/engineering/languages/c/debugging_native_code.md
external: []
---

# Debug Native C

**Use this when:** a C program crashes, gives a wrong answer, leaks or hangs, and reading the code hasn't found it.

## Rules
- **Reproduce it reliably first.** The same input, the same result, every time, before you chase it.
- **Build for debugging:** `-g`, and `-O0` or `-Og` so line numbers match the source.
- **Read the tool's report before guessing.** A sanitizer or Valgrind message usually names the cause; a `printf` hunt is slower than it feels.
- **Change one thing at a time** and keep a note of what you've ruled out.

## Steps
1. **Crash:** run under the debugger (`gdb ./prog` / `lldb ./prog`), reproduce, read the `backtrace`. For a production crash, open the core dump with the exact binary.
2. **Memory bug (most hard crashes):** rebuild with `-fsanitize=address,undefined` and rerun the case; it points at the exact access. If you can't rebuild, run Valgrind Memcheck.
3. **Wrong value you can't trace:** set a watchpoint on the variable (`watch x`); the program stops where it changes.
4. **Threading bug:** rerun under ThreadSanitizer (`-fsanitize=thread`).
5. **OS-level failure (permission, missing file):** trace syscalls — `strace` on Linux, `dtruss` on macOS — and read the failing call's arguments.
6. Once found, add a test that reproduces it before fixing ([testing_and_fuzzing](../testing_and_fuzzing/SKILL.md)).

## Decisions
- If the sanitizers and Valgrind disagree → trust the one that names a specific access; try the other build too.
- If a bug only appears optimised → suspect undefined behaviour the optimiser exposed; run UBSan at `-O2`.
- If unsure → grill the maintainer.
