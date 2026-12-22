---
name: port_code_between_languages
description: >
  Port or rewrite code from one language to another with behaviour preserved:
  tests first, idiom mapping, errors, memory and types, and a gradual path.
  Use when translating a program, replacing a component, or adding a second
  language to a project.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/languages/type_systems_compared.md
  - ../../../../wiki/engineering/languages/memory_management_compared.md
  - ../../../../wiki/engineering/languages/error_handling_compared.md
  - ../../../../wiki/engineering/languages/calling_between_languages.md
  - ../../../../wiki/engineering/languages/choosing_a_language.md
external: []
---

# Port Code Between Languages

**Use this when:** code is translated to another language, a component is rewritten in one, or two languages must share a boundary. Scope: universal.

## Rules
- **Behaviour is the contract, not the lines.** Capture it first as tests or recorded input and output (golden files) from the *old* program.
- **Port idioms, not syntax.** A Python exception becomes a Go error return or a Rust `Result`; a collector-managed object graph becomes owned values or indices; a duck-typed function becomes an interface or trait. Check each against the comparison articles.
- **Make the implicit explicit.** For each source construct, list what the old language did silently (null checks, integer width, string encoding, ordering of map iteration, error propagation) and decide it in the target.
- **Integer widths and overflow:** state the width of every number that crosses over. Do not assume `int` means the same thing.
- **Strings:** state the encoding and whether a string can hold zero bytes.
- **Map and set iteration order differ between languages.** Never port a test that depends on it.
- **Port in small slices that compile and pass tests** and keep both versions runnable until the new one matches.
- **Do not change behaviour and language in the same step.** Bugs found while porting are recorded and fixed afterwards, with their own tests.

## Steps
1. Write characterization tests for the old code: inputs and expected outputs, including errors and edge cases.
2. Draw the module graph; start with the leaves (code that calls nothing else of yours).
3. For each unit: port, compile, run its tests, run the old and new versions on the same input and diff outputs.
4. Where the two languages must run together, put a narrow boundary between them (a command-line call, an HTTP or file contract, or a C-ABI function) and keep it to plain data.
5. Replace callers one at a time; delete the old unit only when nothing uses it. See the evolving-systems article for the strangler pattern.
6. Compare behaviour on realistic data and measure performance before declaring the port done.
7. Run the target language's formatter, linter and sanitizers or race detector.

## Decisions
- If the reason for porting is speed → profile the old code first; a hot function behind a C-ABI boundary may be enough.
- If the reason is memory safety → port the code that parses untrusted input first.
- If the old code is poorly tested → write the tests first, even if it takes longer than the port.
- If the target has no equivalent for a library → decide to wrap it through its C interface, replace it, or stop.
- If unsure → grill the maintainer.
