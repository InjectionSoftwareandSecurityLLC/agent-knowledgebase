---
name: testing_and_fuzzing
description: >
  Test C code and fuzz the parts that handle untrusted input: unit tests under
  the sanitizers, and coverage-guided fuzzing for parsers and decoders. Use when
  writing or hardening C that must be correct, especially on hostile input.
sensitivity: public
wiki:
  - ../../../../../wiki/engineering/languages/c/undefined_behavior.md
  - ../../../../../wiki/engineering/languages/c/warnings_sanitizers_and_static_analysis.md
external: []
---

# Test and Fuzz C

**Use this when:** C needs tests, or it parses input that could be hostile or malformed.

## Rules
- **Run tests under the sanitizers.** A passing test at `-fsanitize=address,undefined -fno-sanitize-recover=all` is worth many without: a test that "passes" while corrupting memory is a false pass.
- **Test behaviour at the boundaries:** empty input, maximum size, off-by-one lengths, NULL where allowed, and the error paths, not just the happy path.
- **Every fixed bug gets a test** that fails before the fix and passes after.
- **Anything that parses untrusted bytes gets a fuzzer.** Reading cannot cover the input space; a fuzzer explores it.
- **Keep tests fast and independent** so they run on every change.

## Steps
1. Write unit tests as small programs (or with a light framework) that return non-zero on failure, wired to `make test`.
2. Build and run them with `-fsanitize=address,undefined`; make the CI build do the same.
3. For a parser/decoder, write a fuzz target: a function taking `(const uint8_t *data, size_t size)` that feeds the bytes to the code under test, built with `-fsanitize=fuzzer,address,undefined` (libFuzzer) or run under AFL++.
4. Seed the fuzzer with a few valid inputs; run it in CI with a time or iteration budget; keep every crashing input as a regression test.
5. Track coverage so you know what the tests and fuzzer actually reach.

## Decisions
- If a fuzzer finds a crash → it's a memory or UB bug; minimise the input, add it as a test, fix it ([memory_safety_review](../memory_safety_review/SKILL.md)).
- If the code can't be fuzzed because it has side effects → refactor the pure parsing into a function that can.
- If unsure → grill the maintainer.
