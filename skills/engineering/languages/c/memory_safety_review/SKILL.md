---
name: memory_safety_review
description: >
  Review C code for the memory and integer bugs that cause crashes and
  vulnerabilities: bounds, ownership, lifetimes, uninitialised reads, and
  overflow. Use when reviewing or hardening any C, your own or someone else's.
sensitivity: public
wiki:
  - ../../../../../wiki/engineering/languages/c/memory_and_pointers.md
  - ../../../../../wiki/engineering/languages/c/undefined_behavior.md
  - ../../../../../wiki/engineering/languages/c/integers_and_conversions.md
  - ../../../../../wiki/engineering/languages/c/strings_and_buffers.md
external: []
---

# C Memory-Safety Review

**Use this when:** reviewing C for the faults that corrupt memory. Pair the reading with tools: a review finds intent, the sanitizers and a fuzzer find what reading misses ([testing_and_fuzzing](../testing_and_fuzzing/SKILL.md)).

## Rules
- **Every buffer access has a known bound.** For each index or pointer walk, find what limits it, and confirm the limit is checked before the access, not after.
- **Every allocation has exactly one owner** and is freed once, on every path. Look for the double path: an early return that skips the free, or two owners that both free.
- **No pointer outlives what it points at.** Flag a returned or stored pointer to a local, to a freed block (use-after-free), or into a buffer that may be `realloc`'d.
- **Every value is initialised before it is read.** Partially filled structs and arrays are a common uninitialised read.
- **Size arithmetic cannot overflow.** `a * b` and `len + 1` for an allocation must be checked (or use `ckd_mul`/`ckd_add`); a wrap makes a short buffer the code treats as long.
- **Signed/unsigned conversions are deliberate.** A negative `int` becoming a huge `size_t` defeats a length check; review every implicit conversion at a boundary.
- **Untrusted length and offset fields are validated** against the actual buffer before use.
- **String functions have room for the terminator** and never assume input is NUL-terminated.

## Steps
1. Read the code against the rules above, listing each buffer, allocation and pointer and what bounds or owns it.
2. Build the tests with `-fsanitize=address,undefined -fno-sanitize-recover=all` and run them; every finding is a real bug.
3. Run a memory checker (Valgrind Memcheck) on a representative run for leaks and uninitialised reads.
4. For any code that parses untrusted input, hand it to a fuzzer ([testing_and_fuzzing](../testing_and_fuzzing/SKILL.md)); crashes are memory bugs.
5. Report each finding with the failing input or path, not just the line.

## Decisions
- If a buffer's bound can't be found by reading → treat it as a bug until proven safe.
- If the fix is a language change (bounds-checked container, a safer language for a new component) → raise it (see the secure_coding subdomain's memory-safety-and-languages article).
- If unsure → grill the maintainer.
