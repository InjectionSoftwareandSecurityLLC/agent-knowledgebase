---
title: Warnings, Sanitizers and Static Analysis for C
summary: The three layers of automated bug-finding for C (compiler warnings, run-time sanitizers, static analysers), what each catches, what it costs, and how to combine them in a build.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/c/project_conventions/SKILL.md
  - ../../../../skills/engineering/languages/c/memory_safety_review/SKILL.md
  - ../../../../skills/engineering/languages/c/testing_and_fuzzing/SKILL.md
external: []
last_verified: 2026-12-11
---

# Warnings, Sanitizers and Static Analysis for C

> **In short:** C compilers accept a great deal of broken code silently, so C projects add three automated checks. Warnings look at each file as it compiles and cost nothing at run time. Sanitizers instrument the program and catch undefined behaviour on the paths your tests run. Static analysers reason about paths no test reached. Each catches bugs the others miss.

## Compiler warnings

`-Wall` does not mean "all warnings". GCC's manual describes it as the warnings "about constructions that some users consider questionable, and that are easy to avoid", and says plainly that some warning flags are not implied by `-Wall`.[^gccwarn] `-Wextra` adds a second group, including `-Wsign-compare` for C.[^gccwarn] A sensible base for any project is:

```text
-std=c23 -Wall -Wextra -Wpedantic
```

and then additional warnings chosen deliberately. The OpenSSF *Compiler Options Hardening Guide* (2026 edition) recommends `-Wall -Wformat -Wformat=2 -Wconversion -Wimplicit-fallthrough -Werror=format-security` for all builds, and for C `-Werror=implicit -Werror=incompatible-pointer-types -Werror=int-conversion`, which turn obsolete constructs into errors.[^openssf] `-Wconversion` is the expensive one to adopt in old code, because it reports every implicit narrowing ([Integers and Conversions](integers_and_conversions.md)).

Clang offers `-Weverything`, which turns on every diagnostic. Its own manual doesn't recommend it: "-Wall -Wextra are a better choice for most projects", and `-Weverything` exposes you to experimental, lower-quality diagnostics on every compiler update.[^clangman]

A wrong `printf` format is a classic bug that warnings catch for free; with `-Werror` this does not build:

<!-- check: fails -->
```c
#include <stdio.h>

int main(void) {
    long bytes = 1L << 40;
    printf("%d bytes\n", bytes);   /* %d expects int: -Wformat, part of -Wall */
}
```

### `-Werror`: when, not whether

Treating warnings as errors keeps the count at zero, but a new compiler release adds warnings, and a source release that builds with `-Werror` breaks for users on newer compilers. The OpenSSF guide therefore recommends the blanket `-Werror` during development but not when distributing source code, and the selective form `-Werror=<warning>` for warnings that should never occur.[^openssf] In practice: `-Werror` in CI and developer builds, off by default in the build a user runs.

## Sanitizers

Sanitizers are compiler instrumentation plus a run-time library. Both GCC and Clang implement the main ones under `-fsanitize=`.[^gccinst]

| Sanitizer | Flag | Finds | Cost (as documented) |
|---|---|---|---|
| AddressSanitizer | `address` | Out-of-bounds access on heap, stack and globals; use after free; use after return; leaks | Typical slowdown 2x[^asan] |
| UndefinedBehaviorSanitizer | `undefined` | Signed overflow, bad shifts, misaligned or null pointers, and more | Small; a trap-only mode needs no runtime[^ubsan] |
| ThreadSanitizer | `thread` | Data races | Typical slowdown 5x–15x, memory 5x–10x[^tsan] |
| MemorySanitizer (Clang) | `memory` | Reads of uninitialised memory | Linux, NetBSD and FreeBSD only; all code must be instrumented[^msan] |
| LeakSanitizer | `leak`, or part of ASan | Memory leaks at exit | On by default with ASan on Linux; on macOS set `ASAN_OPTIONS=detect_leaks=1`[^asan] |

Rules that follow from how they work:

- **ASan and TSan can't be combined** in one build: GCC's manual says `-fsanitize=address` cannot be combined with `-fsanitize=thread`.[^gccinst] Run two test builds. ASan and UBSan combine well and are the usual pair.
- **Compile with `-g`** (and, for readable stacks, `-fno-omit-frame-pointer`) so reports have file and line. On macOS, the ASan manual notes you may need `dsymutil` for line information.[^asan]
- **Make the first report fatal** in tests with `-fno-sanitize-recover=all`, so a UBSan report fails the test instead of scrolling past ([Undefined Behaviour](undefined_behavior.md)).
- **They only see what runs.** A sanitizer says nothing about a path no test exercised. Fuzzing is the way to drive many paths through sanitized code ([Testing and fuzzing](../../../../skills/engineering/languages/c/testing_and_fuzzing/SKILL.md)).
- **They are test tools.** The UBSan and LeakSanitizer documentation both warn that their full runtimes were not designed for security-sensitive production use.[^ubsan][^lsan]

Valgrind's Memcheck finds many of the same memory errors without recompiling, but programs run "much slower (eg. 20 to 30 times)" under it,[^vgquick] and it doesn't support macOS on Apple silicon ([Debugging Native Code](debugging_native_code.md)).

## Static analysis

A static analyser explores paths through the code symbolically, including error paths that tests rarely reach.

- **Clang Static Analyzer**, a part of Clang, does path-sensitive, inter-procedural analysis based on symbolic execution.[^csa] Run it per file with `clang --analyze`, or over a whole build with `scan-build make`.
- **GCC's `-fanalyzer`** does the same kind of analysis inside GCC. Its manual warns that it is "much more expensive than other GCC warnings" and "neither sound nor complete": it can report false positives and miss real bugs.[^fanalyzer]
- **clang-tidy** runs hundreds of checks grouped by prefix, such as `bugprone-*`, `cert-*` and `clang-analyzer-*`, selected with `-checks=`. It reads the project's `compile_commands.json` through `-p <build-path>`.[^tidy]

Here a leak on one error path passes every compiler warning but not the analysers:

<!-- check: run -->
```sh
cat > leak.c <<'C'
#include <stdlib.h>
#include <string.h>

char *copy_name(const char *name, bool upper) {
    char *out = malloc(strlen(name) + 1);
    if (out == nullptr) return nullptr;
    strcpy(out, name);
    if (upper && out[0] == '\0')
        return nullptr;          /* leaks out on this path */
    return out;
}
C
cc -std=c23 -Wall -Wextra -Werror -c leak.c && echo "compiler: no warnings"
cc -std=c23 --analyze leak.c 2>&1 | grep -o 'warning: .*'
```

<!-- check: output -->
```text
compiler: no warnings
warning: Potential leak of memory pointed to by 'out' [unix.Malloc]
```

GCC 16's `-fanalyzer` reports the same bug as `leak of 'out' [CWE-401] [-Wanalyzer-malloc-leak]`.

## Putting them together

| When | What runs |
|---|---|
| Every compile | `-Wall -Wextra` plus chosen extras, `-Werror` in development and CI |
| Every test run in CI | A build with `-fsanitize=address,undefined -fno-sanitize-recover=all -g`; a second with `-fsanitize=thread` if the code uses threads |
| Before merging, or nightly | `clang-tidy` and the Clang Static Analyzer or `gcc -fanalyzer` |
| Continuously, for parsers and decoders | A fuzzer running against a sanitized build |

Different compilers warn about different things. Building with both GCC and Clang in CI catches more than either alone; for example, in testing for this page GCC 16 reported a use-after-free at compile time that Clang 21 only caught at run time with ASan ([Memory and Pointers](memory_and_pointers.md)).

## References

[^gccwarn]: Free Software Foundation, *Using the GNU Compiler Collection*, Options to Request or Suppress Warnings, `-Wall` and `-Wextra`. https://gcc.gnu.org/onlinedocs/gcc/Warning-Options.html (accessed 2026-12-11).
[^openssf]: OpenSSF Best Practices Working Group, *Compiler Options Hardening Guide for C and C++*, 2026-08-20, TL;DR and Treat compiler warnings as errors. https://best.openssf.org/Compiler-Hardening-Guides/Compiler-Options-Hardening-Guide-for-C-and-C++.html (accessed 2026-12-11).
[^clangman]: The Clang Team, *Clang Compiler User's Manual*, Diagnostics, `-Weverything`. https://clang.llvm.org/docs/UsersManual.html (accessed 2026-12-11).
[^gccinst]: Free Software Foundation, *Using the GNU Compiler Collection*, Program Instrumentation Options. https://gcc.gnu.org/onlinedocs/gcc/Instrumentation-Options.html (accessed 2026-12-11).
[^asan]: The Clang Team, *AddressSanitizer*, Clang documentation. https://clang.llvm.org/docs/AddressSanitizer.html (accessed 2026-12-11).
[^ubsan]: The Clang Team, *UndefinedBehaviorSanitizer*, Clang documentation. https://clang.llvm.org/docs/UndefinedBehaviorSanitizer.html (accessed 2026-12-11).
[^tsan]: The Clang Team, *ThreadSanitizer*, Clang documentation. https://clang.llvm.org/docs/ThreadSanitizer.html (accessed 2026-12-11).
[^msan]: The Clang Team, *MemorySanitizer*, Clang documentation. https://clang.llvm.org/docs/MemorySanitizer.html (accessed 2026-12-11).
[^lsan]: The Clang Team, *LeakSanitizer*, Clang documentation, Security Considerations. https://clang.llvm.org/docs/LeakSanitizer.html (accessed 2026-12-11).
[^vgquick]: Valgrind Developers, *The Valgrind Quick Start Guide*. https://valgrind.org/docs/manual/quick-start.html (accessed 2026-12-11).
[^csa]: The Clang Team, *Clang Static Analyzer*. https://clang.llvm.org/docs/ClangStaticAnalyzer.html (accessed 2026-12-11).
[^fanalyzer]: Free Software Foundation, *Using the GNU Compiler Collection*, Options That Control Static Analysis, `-fanalyzer`. https://gcc.gnu.org/onlinedocs/gcc/Static-Analyzer-Options.html (accessed 2026-12-11).
[^tidy]: The Clang Team, *Clang-Tidy*, Extra Clang Tools documentation. https://clang.llvm.org/extra/clang-tidy/ (accessed 2026-12-11).
