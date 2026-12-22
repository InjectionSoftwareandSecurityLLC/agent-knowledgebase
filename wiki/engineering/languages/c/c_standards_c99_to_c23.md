---
title: C Standards from C99 to C23
summary: The editions of ISO C, what each one added or removed, how to tell which one a compiler is using, and what is changing in C23 and the next revision.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/c/project_conventions/SKILL.md
external: []
last_verified: 2026-12-11
---

# C Standards from C99 to C23

> **In short:** C is defined by ISO/IEC 9899, revised every several years. C99 and C11 brought most of what modern C code uses; C17 only fixed defects; C23 (ISO/IEC 9899:2024) is the biggest change since C99. GCC 15 and later compile C23 by default, Clang still defaults to C17 with GNU extensions, so new projects should name the standard explicitly with `-std=c23` or `-std=c17`.

## The editions

C is standardised by ISO/IEC JTC1/SC22/WG14. Each edition sets the value of the predefined macro `__STDC_VERSION__`, which is how code tells them apart.[^annexm]

| Name | Standard | `__STDC_VERSION__` | Headline changes |
|---|---|---|---|
| C90 | ISO/IEC 9899:1990 | not defined | The first ISO standard |
| C95 | ISO/IEC 9899:1990/Amd 1:1995 | `199409L` | Digraphs, wide-character library |
| C99 | ISO/IEC 9899:1999 | `199901L` | `//` comments, `<stdint.h>`, `long long`, `bool`, `inline`, designated initialisers, compound literals, VLAs, `snprintf`, mixed declarations and code; implicit `int` and implicit function declarations removed |
| C11 | ISO/IEC 9899:2011 | `201112L` | Threads and atomics, a memory model, `_Generic`, `_Static_assert`, `_Alignas`, anonymous structs and unions; `gets` removed; some features made optional |
| C17 | ISO/IEC 9899:2018 | `201710L` | No major changes: technical corrections only |
| C23 | ISO/IEC 9899:2024 | `202311L` | See below |

The change lists are in Annex M of the C23 draft.[^annexm] WG14's project page lists each edition's ISO number, and records C17 as published in 2018 and C23 in 2024.[^wg14] The final ISO text is sold by ISO; the committee's working draft N3220, which is what most people read, is freely available.[^wg14]

## What C23 changed

C23's list of major changes runs to several pages.[^annexm] The ones that change everyday code:

- **Keywords instead of macros:** `bool`, `true`, `false`, `static_assert`, `alignas`, `alignof`, `thread_local` are now keywords; `<stdbool.h>` is no longer needed.
- **`nullptr`** and its type `nullptr_t`, a null pointer constant that can't be confused with the integer 0.
- **`constexpr`** objects, `typeof` and `typeof_unqual`, and `auto` for type inference in a single object definition.
- **Empty initialisers** `= {}`, which zero everything, padding included.
- **Attributes** with `[[...]]` syntax: `nodiscard`, `maybe_unused`, `deprecated`, `fallthrough`, `noreturn`, `reproducible`, `unsequenced`.
- **`#embed`** to include a file's bytes as data, plus `#elifdef`, `#elifndef`, `#warning` and `__has_include`.
- **Integers:** two's complement only, `_BitInt(N)`, binary literals and `'` digit separators, checked arithmetic in `<stdckdint.h>` ([Integers and Conversions](integers_and_conversions.md)).
- **Library:** `<stdbit.h>`, `memset_explicit`, `strdup` and `strndup`, `memccpy`, `gmtime_r` and `localtime_r` from POSIX, `free_sized`, and `unreachable()`.
- **Enums** with a fixed underlying type: `enum e : unsigned char { ... }`.

It also removed things:

- **Function definitions with identifier lists** (K&R style) are gone.
- **An empty parameter list means no parameters.** `int f();` used to declare a function with unspecified arguments; in C23 it means the same as `int f(void);`.
- `realloc` with a size of zero became undefined behaviour ([Memory and Pointers](memory_and_pointers.md)).

The second removal is the one most likely to break old code. This compiled, with a warning, as C17; as C23 it is an error:

<!-- check: fails -->
```c
#include <stdio.h>

int add();                     /* before C23: "unspecified arguments"; in C23: no arguments */

int main(void) {
    printf("%d\n", add(2, 3)); /* C23: too many arguments */
}

int add(int a, int b) { return a + b; }
```

This script uses several C23 features together, including `#embed`, which needs a file to read:

<!-- check: run -->
```sh
printf 'hi\n' > banner.txt
cat > c23.c <<'C'
#include <stdio.h>

constexpr int MAX_ITEMS = 4;        /* a typed compile-time constant */

static const char banner[] = {
#embed "banner.txt"                 /* the file's bytes, as an initializer list */
};

int main(void) {
    printf("__STDC_VERSION__ = %ld\n", __STDC_VERSION__);

    int counts[MAX_ITEMS] = {};     /* empty initializer: all zero */
    auto n = sizeof counts / sizeof counts[0];   /* type inferred: size_t */
    typeof(n) total = 0;
    for (typeof(n) i = 0; i < n; i++) total += (size_t)counts[i];

    bool ok = total == 0;           /* bool, true and false are keywords */
    int *p = nullptr;               /* null pointer constant with its own type */
    printf("%d %d %.*s", ok, p == nullptr, (int)sizeof banner, banner);
}
C
cc -std=c23 -Wall -Wextra -Werror c23.c -o c23 && ./c23
```

<!-- check: output -->
```text
__STDC_VERSION__ = 202311
1 1 hi
```

## Which standard is my compiler using?

The default differs by compiler and version, so it's worth checking rather than assuming.

- **GCC 15** changed the default for C from `-std=gnu17` to `-std=gnu23`.[^gcc15] GCC 16 keeps it; on the machine behind this page `gcc-16` reported `__STDC_VERSION__` as `202311L` with no `-std` flag.
- **Clang** still "defaults to gnu17 mode" if no `-std` option is given, according to its user's manual.[^clangman] Apple Clang 21 and Homebrew Clang 23 both reported `201710L` here.
- `-std=c23` asks for ISO C23; `-std=gnu23` is C23 plus GNU extensions. GCC's manual adds that to get all the diagnostics the standard requires you also need `-pedantic` (or `-pedantic-errors`).[^gccstd]

Both compilers list some C23 items as incomplete. Clang's status page marks every standard from C99 to C2y as "Partial" because individual papers are still open.[^cstatus] For individual features, the cppreference compiler-support table records, for example, `#embed` from GCC 15 and Clang 19, and `nullptr` from GCC 13 and Clang 16.[^cppref] GCC's own release notes confirm `#embed` in GCC 15.[^gcc15]

Feature tests in code use `__STDC_VERSION__ >= 202311L` for the language, and C23's `__has_include(<stdbit.h>)` for headers that come from the C library rather than the compiler. That distinction matters: on macOS the system C library didn't yet ship `<stdbit.h>` when this page was written, even though both compilers accepted `-std=c23`.

## What's next: C2y

WG14 is working on the next revision, informally C2y; Clang accepts `-std=c2y` from version 19 for the parts it has implemented, such as the `_Countof` operator.[^cstatus] Alongside it, WG14 is preparing Technical Specification 25755 for `defer`, a scope-based cleanup mechanism ([Error Handling and Cleanup](error_handling_and_cleanup.md)).[^wg14] Neither is stable; don't depend on them in code that must last.

## Choosing a standard for a project

- **New code that builds with current GCC and Clang:** `-std=c23`. The features above remove real classes of bugs (`nullptr`, checked arithmetic, `[[nodiscard]]`, empty initialisers).
- **Code that must build on older toolchains or other compilers:** `-std=c17` (or `c11`), and avoid C23 spellings.
- **Pin it either way.** A default that changes between compiler versions, as GCC's did in 15, turns a toolchain upgrade into a language change.

## References

[^annexm]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, Annex M Change History (M.2 to M.6), 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^wg14]: ISO/IEC JTC1/SC22/WG14, *Project status and milestones*. https://www.open-std.org/jtc1/sc22/wg14/www/projects (accessed 2026-12-11).
[^gcc15]: GCC Team, *GCC 15 Release Series: Changes, New Features, and Fixes*, C. https://gcc.gnu.org/gcc-15/changes.html (accessed 2026-12-11).
[^clangman]: The Clang Team, *Clang Compiler User's Manual*, C Language Features. https://clang.llvm.org/docs/UsersManual.html (accessed 2026-12-11).
[^gccstd]: Free Software Foundation, *Using the GNU Compiler Collection*, Language Standards Supported by GCC. https://gcc.gnu.org/onlinedocs/gcc/Standards.html (accessed 2026-12-11).
[^cstatus]: The Clang Team, *C Support in Clang*. https://clang.llvm.org/c_status.html (accessed 2026-12-11).
[^cppref]: cppreference.com, *Compiler support for C23*. https://en.cppreference.com/w/c/compiler_support/23.html (accessed 2026-12-11).
