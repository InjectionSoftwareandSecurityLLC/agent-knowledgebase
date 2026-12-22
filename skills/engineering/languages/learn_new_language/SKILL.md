---
name: learn_new_language
description: >
  A repeatable way to get productive in a language new to the maintainer, by
  comparing it on type system, memory, errors and tooling against Go, Python
  and C. Use when starting a language, evaluating one, or onboarding a project
  written in one.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/languages/choosing_a_language.md
  - ../../../../wiki/engineering/languages/type_systems_compared.md
  - ../../../../wiki/engineering/languages/memory_management_compared.md
  - ../../../../wiki/engineering/languages/error_handling_compared.md
  - ../../../../wiki/engineering/languages/calling_between_languages.md
  - ../../../../wiki/engineering/languages/language_servers_and_editors.md
  - ../../../../wiki/engineering/languages/rust.md
  - ../../../../wiki/engineering/languages/cpp.md
  - ../../../../wiki/engineering/languages/zig.md
  - ../../../../wiki/engineering/languages/java_and_the_jvm.md
  - ../../../../wiki/engineering/languages/kotlin.md
  - ../../../../wiki/engineering/languages/csharp_and_dotnet.md
  - ../../../../wiki/engineering/languages/swift.md
  - ../../../../wiki/engineering/languages/ruby.md
  - ../../../../wiki/engineering/languages/php.md
  - ../../../../wiki/engineering/languages/lua.md
external: []
---

# Learn a New Language

**Use this when:** a language the maintainer does not use daily has to be read, written or judged. Scope: universal. The maintainer's reference points are Go, Python and C.

## Rules
- **Official sources only:** the language's own site, tutorial, specification and standard-library docs. Look up the current stable version there first; versions move quickly.
- **Install the version the project pins,** or the current stable one for a new project, and write the version into the project (a toolchain file, CI, the README).
- **Answer four questions in the first hour, in writing:** how are types checked, who frees memory, how do errors travel, what are the build, test and format commands. The comparison articles hold the vocabulary.
- **Learn the toolchain before the syntax's corners:** formatter, linter, test runner and package manager are used from day one.
- **Follow the language's grain.** Do not write Go in Rust, or C in Python; use the idioms its own style guide shows.
- **Write down surprises** (a difference from Go, Python or C) in a notes file; the list becomes the project's onboarding page.

## Steps
1. Find the current stable version and the supported-versions policy on the official site.
2. Install the toolchain; run its "hello world" and the project template command (`cargo new`, `dotnet new console`, `go mod init`, and so on).
3. Read the language's official tutorial through the chapters on ownership or memory, errors, and modules.
4. Write the same small program you would write in Go or Python: read a file, parse numbers, print a summary, handle a missing file. Run it on a bad input.
5. Add a test, then run the language's formatter and linter.
6. Read the article for that language, and the comparison article for each of the four questions.
7. Call something across a boundary once (C from the new language, or the new language from Python) if the project will need it.
8. Set up the language server in the editor and confirm it sees the project.

## Decisions
- If the language is for a project that already exists → read that project's build and test setup before the tutorial, and match its style.
- If the language is being chosen → write down the constraints first, then compare two candidates on the same small program.
- If the version found in distribution packages is older than the official stable one → use the official installer or version manager, and pin it.
- If a feature is marked experimental, preview or unstable → do not depend on it in shared code without saying so.
- If unsure → grill the maintainer.
