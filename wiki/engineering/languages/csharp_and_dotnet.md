---
title: C# and .NET
summary: "What .NET and C# are, how the standard-term and long-term releases work, the garbage collector, nullable reference types, async and await, and P/Invoke."
sensitivity: public
skills:
  - ../../../skills/engineering/languages/csharp_project/SKILL.md
  - ../../../skills/engineering/languages/learn_new_language/SKILL.md
external: []
last_verified: 2026-12-11
---

# C# and .NET

> **In short:** C# is the main language of .NET, a free, cross-platform, open-source developer platform with a garbage-collected runtime and a large class library. The platform ships a new major version every year, alternating long-term support (LTS) and standard-term support (STS). As of this writing .NET 11 (STS) is the latest, .NET 10 is the current LTS, and the newest C# version is 15.

Microsoft describes .NET as a platform for building many kinds of applications that can run programs written in multiple languages, with C# the most popular.[^intro] It provides automatic memory management with a garbage collector, is type-safe and memory-safe, and offers concurrency through `async`/`await` and `Task` primitives.[^intro] Safe code is its primary model, while unsafe code enables more manual optimizations.[^intro]

## Versions and support

The download page lists .NET 11.0 (STS, latest release 11.0.1 on December 8, 2026) and .NET 10.0 (LTS, 10.0.16 the same day), both with end of support on November 14, 2028; .NET 9 and .NET 8 are already out of support.[^dl] STS releases have a shorter support period than LTS ones; check the table when planning, as the dates change with each release.[^dl] The C# compiler documentation lists 15.0 as the newest language version it accepts, and says a language version newer than the one associated with your target framework is not supported.[^lang] In practice: pin the target framework and let the language version follow it.

## Memory

The CLR's garbage collector serves as the automatic memory manager: it allocates objects on the managed heap and reclaims those no longer used, and its algorithm is built around generations.[^gc] See [Memory Management Compared](memory_management_compared.md).

## Types and nulls

C# is statically typed. Nullable reference types let you declare which references may hold null, and the compiler warns when your use does not match. The runtime behaviour of the program is unchanged.[^null] Projects created from recent .NET templates set `<Nullable>enable</Nullable>` in the project file.[^null] Treating its warnings as errors in CI is a sensible way to keep it honest. See [Type Systems Compared](type_systems_compared.md).

## Async

`async` and `await` follow the Task asynchronous programming (TAP) model, in which you write code as a sequence of statements, the same as usual, and the compiler performs the transformations.[^async] See [Concurrency Models](../fundamentals/concurrency_models.md).

## Errors

C# reports errors with exceptions, handled with `try` and `catch` blocks.[^exc] See [Error Handling Compared](error_handling_compared.md).

## Native code

P/Invoke gives managed code access to structs, callbacks and functions in unmanaged libraries; new code declares imports with `LibraryImport`.[^pinvoke] See [Calling Between Languages](calling_between_languages.md).

## Tooling

The `dotnet` command-line driver follows a `dotnet <command>` pattern, such as `dotnet new` and `dotnet build`.[^cli] See the skill for the project setup commands.

## References

[^intro]: Microsoft, *Introduction to .NET*, .NET documentation. https://learn.microsoft.com/en-us/dotnet/core/introduction (accessed 2026-12-11).
[^dl]: Microsoft, *Download .NET*, supported versions. https://dotnet.microsoft.com/en-us/download/dotnet (accessed 2026-12-11).
[^lang]: Microsoft, *C# language versioning*, Configure language version. https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/configure-language-version (accessed 2026-12-11).
[^gc]: Microsoft, *Fundamentals of garbage collection*, .NET documentation. https://learn.microsoft.com/en-us/dotnet/standard/garbage-collection/fundamentals (accessed 2026-12-11).
[^null]: Microsoft, *Nullable reference types*, C# documentation. https://learn.microsoft.com/en-us/dotnet/csharp/nullable-references (accessed 2026-12-11).
[^async]: Microsoft, *Asynchronous programming*, C# documentation. https://learn.microsoft.com/en-us/dotnet/csharp/asynchronous-programming/ (accessed 2026-12-11).
[^exc]: Microsoft, *Exceptions and Exception Handling*, C# documentation. https://learn.microsoft.com/en-us/dotnet/csharp/fundamentals/exceptions/ (accessed 2026-12-11).
[^pinvoke]: Microsoft, *Platform Invoke (P/Invoke)*, .NET documentation. https://learn.microsoft.com/en-us/dotnet/standard/native-interop/pinvoke (accessed 2026-12-11).
[^cli]: Microsoft, *.NET CLI overview*, .NET documentation. https://learn.microsoft.com/en-us/dotnet/core/tools/ (accessed 2026-12-11).
