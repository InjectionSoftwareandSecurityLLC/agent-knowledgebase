---
title: Integers and Conversions in C
summary: C's integer types and their sizes, the promotions and conversions that happen silently in every expression, which overflows are defined and which are not, and how to do checked arithmetic in C23.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/c/memory_safety_review/SKILL.md
  - ../../../../skills/engineering/languages/c/project_conventions/SKILL.md
external: []
last_verified: 2026-12-11
---

# Integers and Conversions in C

> **In short:** C converts integers behind your back. Anything smaller than `int` becomes `int` before arithmetic, and when signed meets unsigned the signed value usually becomes unsigned, so `-1` turns into a huge number. Unsigned arithmetic wraps; signed overflow is undefined. Use fixed-width types for data with a defined size, `size_t` for sizes, and C23's `ckd_add`/`ckd_mul` wherever a result might not fit.

Integer bugs are quiet. The program compiles, runs, and produces a number; it is just the wrong number, or a size so large or small that a later copy overruns a buffer. Almost all of them come from three rules: how big the types are, how they are converted, and what happens when a result doesn't fit.

## How big is an `int`?

The standard sets minimum ranges[^limits] and an ordering of *ranks* (`long long` above `long` above `int` above `short` above `signed char`), not exact sizes.[^rank] The sizes come from the platform's data model. Arm's procedure-call standard gives the two in common use on 64-bit systems: LP64, the "SysV-like data model where int is 32-bit, but long int and pointer are 64-bit", and LLP64, the "Windows-like data model where int and long int are 32-bit".[^aapcs]

| Type | LP64 (Linux, macOS, BSDs) | LLP64 (64-bit Windows) |
|---|---|---|
| `int` | 32 bits | 32 bits |
| `long` | 64 bits | 32 bits |
| `long long` | 64 bits | 64 bits |
| pointer, `size_t` | 64 bits | 64 bits |

The practical rule: never use `long` for "a 64-bit number". Use `int64_t` and friends from `<stdint.h>` when the width matters (file formats, protocols, hashes), `size_t` for sizes and counts of objects, and `int` for ordinary small numbers.

Plain `char` is a third trap. It behaves like either `signed char` or `unsigned char`, the implementation's choice.[^char] Arm's 64-bit procedure-call standard maps `char` to an unsigned byte,[^aapcs] but platforms may differ: on the Apple arm64 machine behind this page, Apple Clang did not define `__CHAR_UNSIGNED__` (so `char` is signed) while a GCC cross-compiler for `aarch64-linux-musl` did, so the same code can see a byte of `0xFF` as `-1` on one and `255` on the other. Use `unsigned char` (or `uint8_t`) for bytes.

## Promotions and the usual arithmetic conversions

Before most arithmetic, values of a type smaller than `int` are converted to `int` (or to `unsigned int` if `int` can't hold all their values). These are the *integer promotions*.[^promote] Then, for a binary operator, the *usual arithmetic conversions* bring both operands to a common type. For integers, in order:[^uac]

1. Same type after promotion: done.
2. Both signed or both unsigned: the lower rank converts to the higher.
3. The unsigned operand's rank is at least the signed one's: **the signed operand becomes unsigned.**
4. The signed type can represent every value of the unsigned type: the unsigned operand becomes signed.
5. Otherwise both become the unsigned version of the signed type.

Rule 3 is the one that bites: `-1 < 1u` is false, because `-1` converted to `unsigned int` is `UINT_MAX`. Converting to an unsigned type is always defined, done by adding or subtracting one more than the maximum value until the value fits; converting an out-of-range value to a *signed* type gives an implementation-defined result or raises a signal.[^convert]

This program shows promotion, narrowing, the mixed-sign conversion, a checked addition and the right way to print fixed-width types:

<!-- check: run -->
```c
#include <inttypes.h>
#include <limits.h>
#include <stdckdint.h>
#include <stdint.h>
#include <stdio.h>

int main(void) {
    uint8_t a = 200, b = 100;
    int sum = a + b;               /* both promoted to int: 300 */
    uint8_t narrowed = a + b;      /* 300 converted to uint8_t: 300 - 256 */
    printf("%d %d\n", sum, narrowed);

    int minus_one = -1;
    printf("%u\n", (unsigned int)minus_one);   /* what -1 becomes in a mixed comparison */

    int32_t total;
    if (ckd_add(&total, INT32_MAX, 1))
        puts("INT32_MAX + 1 does not fit");

    int64_t big = INT64_C(1) << 40;
    printf("%" PRId64 " %zu\n", big, sizeof big);
}
```

<!-- check: output -->
```text
300 44
4294967295
INT32_MAX + 1 does not fit
1099511627776 8
```

Compilers warn about the mixed comparison. `-Wsign-compare` is part of `-Wextra` for C, in both GCC and Clang, so with `-Werror` this does not build:[^wsign]

<!-- check: fails -->
```c
#include <stdio.h>

int main(void) {
    unsigned int u = 1;
    int i = -1;
    if (i < u) puts("less"); else puts("not less");   /* prints "not less" */
}
```

Narrowing assignments such as `uint8_t narrowed = a + b;` are not covered by `-Wall -Wextra`. GCC's `-Wconversion` warns about implicit conversions that may alter a value, including signed to unsigned and conversions to smaller types, but not explicit casts.[^wconv] It is noisy on existing code, which is why it isn't in `-Wall`.

## When a result doesn't fit

| Operation | Behaviour |
|---|---|
| Unsigned `+ - *` overflows | Defined: wraps modulo 2ⁿ |
| Signed `+ - *` overflows | **Undefined**[^expr] |
| `x / 0`, `x % 0` | **Undefined**[^div] |
| `INT_MIN / -1` | **Undefined**: the quotient isn't representable[^div] |
| Shift count negative, or ≥ the promoted operand's width | **Undefined**[^shift] |
| Left shift of a negative value, or one whose result doesn't fit | **Undefined**[^shift] |
| Right shift of a negative value | Implementation-defined[^shift] |

C23 settled one old question: signed integers are now two's complement everywhere; earlier editions also allowed other sign representations.[^twos] That makes the bit patterns predictable but does *not* make signed overflow wrap. It is still undefined, and optimisers rely on that ([Undefined Behaviour](undefined_behavior.md)).

### Checked arithmetic in C23

`<stdckdint.h>` adds `ckd_add`, `ckd_sub` and `ckd_mul`. Each computes the mathematically exact result as if in an infinitely wide signed type, stores it converted to the result's type, and returns `false` only if the stored value is correct.[^ckd] The operands may be any integer type except plain `char`, `bool`, bit-precise and enumerated types.[^ckd] This replaces the hand-written checks that are easy to get wrong, and the classic use is sizing an allocation: `ckd_mul(&bytes, count, sizeof *p)` before `malloc(bytes)` ([Memory and Pointers](memory_and_pointers.md) has the full example). GCC and Clang also provide `__builtin_add_overflow` and friends for older standards.

### Sizes and indexes

`size_t` is unsigned, so `n - 1` with `n == 0` is `SIZE_MAX`, and a loop `for (size_t i = n - 1; i >= 0; i--)` never ends because `i >= 0` is always true (GCC's `-Wextra` includes `-Wtype-limits`, which flags it;[^wtl] Apple Clang 21 gave no warning with `-Wall -Wextra`). Count down with `for (size_t i = n; i-- > 0;)` instead. Print `size_t` with `%zu`; the `z` length modifier exists for exactly that.[^printf]

## Other C23 additions

- **`_BitInt(N)`**: a signed or unsigned integer of exactly `N` bits, up to the implementation's `BITINT_MAXWIDTH`, which is at least the width of `unsigned long long`.[^bitint] Useful for hardware registers and protocol fields.
- **`<stdbit.h>`**: portable bit counting and byte-order queries (see [Structs, Alignment and ABI](structs_alignment_and_abi.md)).
- **Binary literals and digit separators**: `0b1010'0101`.[^c23list]

## References

[^rank]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §6.3.1.1 Boolean, characters, and integers, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^aapcs]: Arm Limited, *Procedure Call Standard for the Arm 64-bit Architecture (AArch64)*, Terms and abbreviations and Arm C and C++ language mappings. https://raw.githubusercontent.com/ARM-software/abi-aa/main/aapcs64/aapcs64.rst (accessed 2026-12-11).
[^char]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §6.2.5 Types, paragraph 20, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^promote]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §6.3.1.1 Boolean, characters, and integers, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^uac]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §6.3.1.8 Usual arithmetic conversions, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^convert]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §6.3.1.3 Signed and unsigned integers, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^wsign]: Free Software Foundation, *Using the GNU Compiler Collection*, Options to Request or Suppress Warnings, `-Wsign-compare`. https://gcc.gnu.org/onlinedocs/gcc/Warning-Options.html (accessed 2026-12-11).
[^wconv]: Free Software Foundation, *Using the GNU Compiler Collection*, Options to Request or Suppress Warnings, `-Wconversion`. https://gcc.gnu.org/onlinedocs/gcc/Warning-Options.html (accessed 2026-12-11).
[^expr]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §6.5.1 Expressions, General, paragraph 5, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^div]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §6.5.6 Multiplicative operators, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^shift]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §6.5.8 Bitwise shift operators, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^twos]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §6.2.6.2 Integer types, NOTE 2, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^ckd]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §7.20 Checked Integer Arithmetic, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^printf]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §7.23.6.1 The fprintf function, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^limits]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §5.2.5.3.2 Characteristics of integer types <limits.h>, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^bitint]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §5.2.5.3.2 and §6.2.5 Types, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^c23list]: cppreference.com, *C23*. https://en.cppreference.com/w/c/23.html (accessed 2026-12-11).
[^wtl]: Free Software Foundation, *Using the GNU Compiler Collection*, Options to Request or Suppress Warnings, `-Wtype-limits`. https://gcc.gnu.org/onlinedocs/gcc/Warning-Options.html (accessed 2026-12-11).
