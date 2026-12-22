---
name: csharp_project
description: >
  Start or work on a C# project on .NET: SDK and target-framework choice,
  nullable reference types, warnings, tests and the dotnet commands. Use
  whenever C# or .NET code is written, reviewed or added to a project.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/languages/csharp_and_dotnet.md
  - ../../../../wiki/engineering/languages/type_systems_compared.md
  - ../../../../wiki/engineering/languages/error_handling_compared.md
external: []
---

# C# Project

**Use this when:** C# or .NET code is written, changed or reviewed, or a .NET project is created. Scope: universal, but an existing project's target framework and conventions win.

## Rules
- **Target a supported release:** the current LTS (.NET 10 as of December 2026), unless a dependency forces otherwise. STS releases (.NET 11) are for trying features early. Check the support table before choosing.
- **The language version follows the target framework.** Do not set `LangVersion` to something newer than the framework supports; it is not supported.
- **Nullable reference types on:** `<Nullable>enable</Nullable>` (the default in recent templates). Fix warnings rather than suppressing them with `!`.
- **Warnings as errors in CI:** `<TreatWarningsAsErrors>true</TreatWarningsAsErrors>`, or `-warnaserror` on the build command.
- **Asynchronous code uses `async` and `await`,** not hand-written callbacks.
- **Errors are exceptions:** catch only what you can handle; do not catch `Exception` to hide a failure.
- **Native calls:** `LibraryImport` for P/Invoke; keep the unmanaged boundary in one small class.

## Steps
1. New project: `dotnet new console -o App` (or `classlib`, `xunit` for a test project).
2. Loop: `dotnet build`, `dotnet run --project App`, `dotnet test`.
3. Restore is part of build; commit the project files and any lock file, not `bin/` or `obj/`.
4. CI: `dotnet build -warnaserror` and `dotnet test` on the pinned SDK version.

## Decisions
- If the project must also run on a platform the LTS lacks → check the platform's support in the download table first.
- If a library should be usable from older frameworks → say so in the target framework list; do not multi-target by default.
- If a team uses a different test framework → follow it; do not mix two.
- If unsure → grill the maintainer.
