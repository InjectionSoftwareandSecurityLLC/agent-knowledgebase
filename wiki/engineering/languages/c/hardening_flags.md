---
title: Hardening Flags for C
summary: The compiler and linker options that turn classes of C bug into build errors or safe crashes, why each one helps, and the recommended baseline set.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/c/project_conventions/SKILL.md
external: []
last_verified: 2026-12-11
---

# Hardening Flags for C

> **In short:** C hands you no safety for free, but the compiler and linker will add a lot of it if you ask. One group of flags makes the compiler warn about dangerous code; another adds cheap run-time checks that turn a buffer overflow or stack smash into an immediate, contained crash instead of a silent exploit. The OpenSSF publishes a recommended baseline; adopt it wholesale rather than picking flags one at a time.

A C program built with no special flags trusts its own code completely: an overflow corrupts memory and runs on. The flags on this page are defence in depth. They do not fix bugs — only correct code does that — but they make whole classes of bug loud and safe instead of quiet and dangerous, usually for a few percent of performance. The authority here is the OpenSSF *Compiler Options Hardening Guide for C and C++*, whose recommendations target GCC and Clang.[^ossf]

## Two kinds of flag

- **Warnings** ask the compiler to detect suspect code at build time. On their own they only print; `-Werror` makes them stop the build. The OpenSSF guide advises "a blanket `-Werror` to treat all warnings as errors during development", but warns against shipping it in that blanket form because it "creates a dependency on specific toolchain vendors and versions" — use the selective `-Werror=<flag>` in released source.[^ossf] Warnings and static analysis have their own page: [warnings, sanitizers and static analysis](warnings_sanitizers_and_static_analysis.md).
- **Run-time protections** compile extra checks into the program. These are the focus here. Each targets a specific, common failure.

## The protections and what they catch

| Flag | Turns a… | into… |
|---|---|---|
| `-D_FORTIFY_SOURCE=3` | overflow in `memcpy`, `strcpy`, `sprintf` and friends | a detected abort, by replacing them with checked versions when the size is known |
| `-fstack-protector-strong` | stack buffer overflow | a controlled abort — it detects "overflows in buffers allocated on the program stack at run-time"[^ossf] |
| `-fstack-clash-protection` | large stack jump that skips the guard page | a reliable fault instead of silent corruption of another region |
| `-fcf-protection=full` (x86-64) / `-mbranch-protection=standard` (aarch64) | hijacked indirect call or return | a fault, via hardware control-flow integrity |
| `-fPIE -pie` (executables) | predictable code address | a randomised one (ASLR), so an attacker cannot know where code sits |
| `-Wl,-z,relro -Wl,-z,now` | writable relocation table after startup | a read-only one, closing a common overwrite target |
| `-Wl,-z,noexecstack` | executable stack | a non-executable one |
| `-fstrict-flex-arrays=3` | sloppy trailing-array access | one the bounds checks can actually see |

`-D_FORTIFY_SOURCE` needs optimisation on (at least `-O1`) to compute the sizes it checks, and its support varies between compilers and C standard library implementations.[^ossf] `=3` is the strongest level; `=2` is the widely-supported fallback.

## The baseline, as one block

The guide's recommended set, for a GCC/Clang build of an executable:

```sh
CFLAGS="-O2 -Wall -Wextra -Wformat -Wformat=2 -Wconversion -Wtrampolines -Wimplicit-fallthrough \
  -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=3 \
  -fstack-protector-strong -fstack-clash-protection \
  -fstrict-flex-arrays=3 \
  -fPIE -pie"
LDFLAGS="-Wl,-z,relro -Wl,-z,now -Wl,-z,noexecstack -Wl,--as-needed"
```

Add `-fcf-protection=full` on x86-64 and `-mbranch-protection=standard` on aarch64. The exact list and per-option discussion live in the guide; treat its current version as the source of truth, because the recommended set changes as compilers and attacks evolve.

## Rules that make the flags count

- **Set them explicitly in your build.** A compiler from a distribution may arrive with some of these on or off by default; the guide recommends "explicitly enabling desired compiler flags in your build scripts … rather than relying on the toolchain defaults".[^ossf] A build is only as hardened as its own flags say.
- **Harden release builds, not just debug.** These protect the binary that ships. A hardened debug build that becomes an unhardened release helps no one.
- **Measure if you must, but start with them on.** The costs are small — `-D_GLIBCXX_ASSERTIONS` has reported slowdowns "up to 6%",[^ossf] most others far less — and the default should be protected, with a flag removed only when a profile proves it matters on a hot path.
- **Sanitizers are for testing, not shipping.** AddressSanitizer and friends ([that page](warnings_sanitizers_and_static_analysis.md)) are heavier and expose information; they find bugs in CI. The flags here are cheap enough to ship.

## A note on platforms

The guide targets GCC and Clang, and some options are Linux- or architecture-specific: `-fcf-protection` is x86, `-mbranch-protection` is aarch64, and the `-Wl,-z,*` linker options are GNU ld / lld features. On macOS, Apple's toolchain enables much of this (PIE, non-executable stack, ASLR) by default and spells some options differently. Verify what your platform's compiler already does rather than assuming, and keep the explicit flags where they are honoured.

## Further reading

- OpenSSF Best Practices Working Group, [*Compiler Options Hardening Guide for C and C++*](https://best.openssf.org/Compiler-Hardening-Guides/Compiler-Options-Hardening-Guide-for-C-and-C++.html): the recommended set, each option explained, kept current.

## References

[^ossf]: OpenSSF Best Practices Working Group, *Compiler Options Hardening Guide for C and C++*. https://best.openssf.org/Compiler-Hardening-Guides/Compiler-Options-Hardening-Guide-for-C-and-C++.html (accessed 2026-12-11).
