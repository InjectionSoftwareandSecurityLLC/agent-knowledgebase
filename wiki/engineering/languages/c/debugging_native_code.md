---
title: Debugging Native Code
summary: How to find the cause of a crash or misbehaviour in a compiled C program with a debugger, a memory-error detector, system-call tracing, and core dumps.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/c/project_conventions/SKILL.md
  - ../../../../skills/engineering/languages/c/debug_native/SKILL.md
external: []
last_verified: 2026-12-11
---

# Debugging Native Code

> **In short:** A C program gives you a crash address, not a stack trace, so debugging is about recovering the story behind it. Build with `-g` and little optimisation, then reach for the right tool: a debugger (GDB or LLDB) to stop and inspect a live program, a memory-error detector (Valgrind or the sanitizers) to find the undefined behaviour behind a crash, a core dump to debug a crash after the fact, and a system-call tracer to see what the program asked the OS to do.

Native code has no managed runtime to hand you a tidy exception. A bug surfaces as a segfault, a wrong number, or silent corruption. The skill is choosing the tool that turns that into a cause, and all of them work far better when the program carries debug information.

## Build for debugging first

Compile with `-g` to include debugging information, and keep optimisation low (`-O0` or `-Og`) while investigating. "Compile your program with `-g`"[^vg] is the first step Valgrind's own guide gives, because without it every tool reports raw addresses instead of file-and-line. At `-O2` the compiler inlines functions and reorders code, so the debugger's line numbers stop matching the source; drop to `-Og`, which optimises without destroying that mapping, or `-O0`. Keep a bug reproducible before you chase it: the same input, the same result, every time.

## A debugger: GDB and LLDB

A debugger stops a program and lets you look inside. GDB is the Linux default; LLDB is its LLVM counterpart and the default on macOS. The commands map almost one to one — GDB's `break main` is LLDB's `breakpoint set --name main`.[^map] The workflow is the same whichever you use:

| Goal | GDB | LLDB |
|---|---|---|
| Start, stopping at a breakpoint | `break main`, `run` | `breakpoint set -n main`, `process launch`[^map] |
| Step over / into a line | `next` / `step` | `next` / `step` |
| Print a value | `print expr` | `print expr` |
| Where am I? | `backtrace` | `thread backtrace` |
| Watch a variable change | `watch x` | `watch set var x` |

The highest-value habit is the **watchpoint**: when a variable holds a wrong value and you cannot see where it was written, `watch` stops the program the instant it changes, which usually lands you on the guilty line. For a crash, run the program in the debugger, let it fault, and read the backtrace — that alone names the function and line.

## Memory errors: Valgrind and sanitizers

Most hard C bugs are undefined behaviour — a read past an array, a use of freed memory, a read of an uninitialised value — that corrupts something now and crashes somewhere else later. Two tools make the cause visible at the point it happens:

- **Valgrind's Memcheck** runs the program on a synthetic CPU and checks every memory access. It reports uninitialised reads (`Conditional jump or move depends on uninitialised value(s)`[^mc]) and, at exit, leaks it classifies — a block is `"Definitely lost"` when "no pointer to the block can be found".[^mc] Nothing to recompile; it is slow but thorough, and it needs `-g` to name lines.
- **The sanitizers** (`-fsanitize=address`, `-fsanitize=undefined`) are compiled into the program and are far faster, so they belong in your test runs. They are covered in [warnings, sanitizers and static analysis](warnings_sanitizers_and_static_analysis.md). Rule of thumb: sanitizers on every test run, Valgrind when a bug still hides or you cannot rebuild.

The two approaches overlap but are not identical; a bug one misses the other sometimes catches.

## Core dumps: debugging after the crash

When a program crashes in production or in CI, a core dump captures its memory at the moment of death so you can debug it later. Enable them (`ulimit -c unlimited` on the shell), reproduce the crash, then open the core with the matching binary — `gdb ./prog core` or `lldb ./prog -c core` — and run `backtrace`. LLDB can also save the state of a live process as a core file.[^map] A core is only useful with the exact binary that produced it and its debug info, so keep the unstripped build (or its separate debug file) for anything you ship.

## System-call tracing

When the question is what the program asked the operating system to do — which files it opened, why a network call failed — trace its system calls. On Linux that is `strace ./prog`; macOS has no `strace` and uses `dtruss` (which needs elevated privileges and relaxed system integrity protection). This is the fastest way to answer the question *it says permission denied, but on what?* — the trace shows the exact failing call and its arguments. `ltrace` does the same for library calls on Linux.

## A method, not just tools

The tools serve a method. Reproduce the bug reliably. Read the actual error — a sanitizer or Valgrind report usually names the cause outright. If it does not, form one hypothesis about what is wrong, use a breakpoint or watchpoint to test just that, and narrow down. Change one thing at a time. Guessing and scattering `printf` is slower than it feels; a watchpoint on the corrupted variable often finds in one run what print statements chase for an hour. The general discipline of debugging applies here as in any language.

## Further reading

- The Valgrind Developers, [*The Valgrind Quick Start Guide*](https://valgrind.org/docs/manual/quick-start.html): enough to find a real leak in ten minutes.
- The LLDB Team, [*GDB to LLDB command map*](https://lldb.llvm.org/use/map.html): every command you know in GDB, in LLDB, side by side.

## References

[^vg]: The Valgrind Developers, *The Valgrind Quick Start Guide*. https://valgrind.org/docs/manual/quick-start.html (accessed 2026-12-11).
[^map]: The LLDB Team, *GDB to LLDB command map*. https://lldb.llvm.org/use/map.html (accessed 2026-12-11).
[^mc]: The Valgrind Developers, *Memcheck: a memory error detector*, The Valgrind User Manual. https://valgrind.org/docs/manual/mc-manual.html (accessed 2026-12-11).
