---
title: Undefined Behaviour in C
summary: What the C standard means by undefined, unspecified and implementation-defined behaviour, why optimisers exploit undefined behaviour, the cases that bite most often, and how to find them.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/c/memory_safety_review/SKILL.md
  - ../../../../skills/engineering/languages/c/testing_and_fuzzing/SKILL.md
external: []
last_verified: 2026-12-11
---

# Undefined Behaviour in C

> **In short:** undefined behaviour (UB) is any operation the C standard places no requirements on. The compiler may assume it never happens and optimise on that basis, so a bug can change code far from where it sits, and the same program can behave differently at `-O0` and `-O2`. Test with UBSan and ASan, and write checks that run *before* the risky operation.

## Three kinds of open behaviour

The C standard sorts behaviour it leaves open into three bins, and they are very different in practice.

| Term | Meaning | Example from the standard |
|---|---|---|
| Implementation-defined | One of several choices, and the implementation documents which | Whether a right shift of a negative number copies the sign bit |
| Unspecified | One of several choices, not documented, possibly different each time | The order in which function arguments are evaluated |
| Undefined | "this document imposes no requirements" | Dereferencing a null pointer |

The definitions and examples are in §3.5.[^terms] Implementation-defined and unspecified behaviour are things to know about; undefined behaviour is a bug. The standard's note on UB says the possibilities range from "ignoring the situation completely with unpredictable results" to stopping translation or execution with a diagnostic.[^terms] Annex J.2 lists the cases: 221 numbered items in the C23 draft.[^j2]

C23's draft also limits how far UB reaches back in time. A note in §3.5.3 says that observable behaviour which happens *before* the undefined operation still appears as specified.[^terms] What happens after it is unconstrained.

## Why compilers lean on it

UB is what lets a C compiler produce fast code without proving facts it can't see. Chris Lattner's three-part essay on the LLVM blog gives the reasoning. Because signed overflow is undefined, a loop like `for (i = 0; i <= N; ++i)` can be assumed to run exactly N+1 times; if overflow wrapped instead, the compiler would have to allow for an infinite loop when `N` is `INT_MAX`, which "disables these important loop optimizations".[^lattner1] Because of the type-based aliasing rules, Clang can turn a loop of float stores into one `memset`; `-fno-strict-aliasing` forbids that, and the loop becomes 10,000 separate stores.[^lattner1]

The same reasoning produces surprises. Lattner shows a function that dereferences a pointer and then checks it for null. Since the dereference would already be UB if the pointer were null, the optimiser deletes the check.[^lattner2]

Here is a smaller case. `x + 1 > x` is always true *unless* the addition overflows, and overflow is UB, so the compiler may fold the whole expression to `true`:

<!-- check: run -->
```sh
cat > overflow.c <<'C'
#include <limits.h>
#include <stdio.h>

bool grows(int x) { return x + 1 > x; }

int main(void) {
    volatile int big = INT_MAX;   /* volatile: the compiler can't see the value */
    printf("%s\n", grows(big) ? "true" : "false");
}
C
for opt in -O0 -O2; do
    cc -std=c23 $opt overflow.c -o overflow && printf '%s: ' "$opt" && ./overflow
done
cc -std=c23 -O2 -fwrapv overflow.c -o overflow && printf -- '-O2 -fwrapv: ' && ./overflow
```

<!-- check: output -->
```text
-O0: false
-O2: true
-O2 -fwrapv: false
```

That output is from Apple Clang 21 on macOS; GCC 16 printed `true` even at `-O0`. Neither answer is wrong: the program has no defined meaning, and a different compiler or version may print something else. `-fwrapv` tells the compiler that signed arithmetic wraps, which turns the overflow into defined behaviour, so `INT_MAX + 1` becomes `INT_MIN` and the comparison is false.[^gcccg]

## The cases that bite most

| UB | Where in C23 | Catch it with |
|---|---|---|
| Signed integer overflow (the result isn't representable) | §6.5.1 ¶5[^expr] | UBSan `signed-integer-overflow` |
| Shift by a negative count or by at least the operand's width | §6.5.8[^shift] | UBSan `shift` |
| Division by zero, and `INT_MIN / -1` | §6.5.6[^div] | UBSan `integer-divide-by-zero`, `signed-integer-overflow` |
| Using an object outside its lifetime (use after free, returned local address) | §6.2.4[^lifetime] | ASan |
| Pointer arithmetic outside an array (other than one past the end) | §6.5.7[^add] | ASan, when the pointer is used to access memory |
| Reading an uninitialised local whose address was never taken | §6.3.2.1[^lvalue] | `-Wuninitialized`, MemorySanitizer (Linux and NetBSD only)[^msan] |
| Modifying a variable twice without sequencing, `i = i++ + 1` | §6.5.1 ¶2[^expr] | `-Wunsequenced` (Clang), `-Wsequence-point` (GCC) |
| Reading an object through an lvalue of an incompatible type | §6.5.1 ¶7[^expr] | Hard to detect; use `memcpy` to reinterpret bytes |
| A data race between threads | §5.1.2.5[^race] | ThreadSanitizer |

Unsigned arithmetic, by contrast, is defined: it wraps modulo 2ⁿ. Clang's UBSan has an `unsigned-integer-overflow` check anyway, because wrapping is often a bug, but it is not part of `-fsanitize=undefined` and the documentation is explicit that what it reports is not undefined behaviour.[^ubsan]

## Finding it

**Run the tests with sanitizers.** UBSan instruments the program and reports each UB it observes at run time.[^ubsan] With `-fno-sanitize-recover=all` the first report stops the program, which is what a test suite wants:

<!-- check: fails -->
```c
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>

int main(int argc, char **argv) {
    (void)argv;
    int x = INT_MAX - 1 + argc;   /* INT_MAX when run with no arguments */
    printf("%d\n", x + 1);        /* runtime error: signed integer overflow */
    return EXIT_SUCCESS;
}
```

Sanitizers only see the paths your tests execute, so pair them with fuzzing ([Testing and fuzzing](../../../../skills/engineering/languages/c/testing_and_fuzzing/SKILL.md) is the skill) and with compiler warnings and static analysis ([Warnings, Sanitizers and Static Analysis](warnings_sanitizers_and_static_analysis.md)).

**Check before, not after.** `if (a + b < a)` tests for overflow *after* it has happened, which is too late for signed types: the compiler may delete the test. Check the operands first, or use C23's `ckd_add`, `ckd_sub` and `ckd_mul`, which report whether the mathematically correct result fit ([Integers and Conversions](integers_and_conversions.md)).

**Change the language with flags, knowingly.** GCC and Clang accept `-fwrapv` (signed overflow wraps), `-fno-strict-aliasing` (no type-based aliasing assumptions) and `-fno-delete-null-pointer-checks`.[^gcccg][^gccopt] Each removes a class of UB from *your build*, at some cost in speed, but the code is then no longer portable C: another compiler, or a build without the flag, brings the UB back. GCC turns `-fstrict-aliasing` on at `-O2`, `-O3` and `-Os`, and its manual notes that reading a different union member than the one last written is allowed in C even then.[^gccopt]

**Production builds.** The UBSan documentation warns that its full runtime is meant for testing and may weaken a program's security; for security-sensitive deployments it suggests the minimal runtime or trap mode, `-fsanitize-trap=all`, where each check is a trap instruction and no runtime library is linked.[^ubsan]

## Further reading

- Chris Lattner, [*What Every C Programmer Should Know About Undefined Behavior*](https://blog.llvm.org/2011/05/what-every-c-programmer-should-know.html), parts 1 to 3: the clearest explanation of why optimisers behave this way.
- Annex J.2 of the [C23 draft](https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf): the full list, each item pointing to its rule.

## References

[^terms]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §3.5.1, §3.5.3 and §3.5.4, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^j2]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, Annex J.2 Undefined behavior, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^lattner1]: Chris Lattner, *What Every C Programmer Should Know About Undefined Behavior #1/3*, The LLVM Project Blog, 2011. https://blog.llvm.org/2011/05/what-every-c-programmer-should-know.html (accessed 2026-12-11).
[^lattner2]: Chris Lattner, *What Every C Programmer Should Know About Undefined Behavior #2/3*, The LLVM Project Blog, 2011. https://blog.llvm.org/2011/05/what-every-c-programmer-should-know_14.html (accessed 2026-12-11).
[^gcccg]: Free Software Foundation, *Using the GNU Compiler Collection*, Options for Code Generation Conventions, `-fwrapv`. https://gcc.gnu.org/onlinedocs/gcc/Code-Gen-Options.html (accessed 2026-12-11).
[^gccopt]: Free Software Foundation, *Using the GNU Compiler Collection*, Options That Control Optimization, `-fstrict-aliasing` and `-fdelete-null-pointer-checks`. https://gcc.gnu.org/onlinedocs/gcc/Optimize-Options.html (accessed 2026-12-11).
[^expr]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §6.5.1 Expressions, General, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^shift]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §6.5.8 Bitwise shift operators, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^div]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §6.5.6 Multiplicative operators, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^lifetime]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §6.2.4 Storage durations of objects, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^add]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §6.5.7 Additive operators, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^lvalue]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §6.3.2.1 Lvalues, arrays, and function designators, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^race]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §5.1.2.5 Multi-threaded executions and data races, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^ubsan]: The Clang Team, *UndefinedBehaviorSanitizer*, Clang documentation. https://clang.llvm.org/docs/UndefinedBehaviorSanitizer.html (accessed 2026-12-11).
[^msan]: The Clang Team, *MemorySanitizer*, Clang documentation, Supported Platforms. https://clang.llvm.org/docs/MemorySanitizer.html (accessed 2026-12-11).
