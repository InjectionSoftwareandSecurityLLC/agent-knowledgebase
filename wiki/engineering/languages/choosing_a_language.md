---
title: Choosing a Language
summary: "How to pick a language for a task: the questions that matter, where each mainstream language is strongest, and the current stable version of each as of December 2026."
sensitivity: public
skills:
  - ../../../skills/engineering/languages/learn_new_language/SKILL.md
  - ../../../skills/engineering/languages/port_code_between_languages/SKILL.md
external: []
last_verified: 2026-12-11
---

# Choosing a Language

> **In short:** Pick the language that fits the constraint that cannot move: where the code must run, who must maintain it, what must be guaranteed, and which libraries already exist. Speed of the language is rarely the deciding factor. Start from your constraints, check the ecosystem, and prefer what the team already knows unless a constraint rules it out.

There is no best language. There are languages whose design choices line up with a task. This article gives the questions to ask and a short map. The comparisons behind the map are in [Type Systems Compared](type_systems_compared.md), [Memory Management Compared](memory_management_compared.md), [Error Handling Compared](error_handling_compared.md) and [Calling Between Languages](calling_between_languages.md).

## The questions

1. **Where does it run?** A browser, a phone, a server, a microcontroller, inside another program as a scripting layer. This often decides the answer outright.
2. **What failure is unacceptable?** Memory-corruption bugs point toward languages with ownership or a collector. Latency spikes point away from collectors. See [Memory Management Compared](memory_management_compared.md).
3. **How long will it live, and who will maintain it?** A language the team can read in two years beats a clever one. Hiring, tooling and library depth count.
4. **What already exists?** Libraries, frameworks, and existing code to call into. If most of the value is in a library, the language is whatever that library speaks.
5. **How will it ship?** One static binary, a runtime the user must install, a container, a package on a registry.
6. **How fast must it be, honestly?** Measure before choosing. Most programs wait on a network or a database, not on the language. See [Performance and Profiling in Go](go/performance_and_profiling.md) and [Performance and Profiling in Python](python/performance_and_profiling.md) for how to measure.

## A map

These are summaries of each language's own stated purpose or design, plus judgement about fit.

| Language | Strongest where | Think twice when |
|---|---|---|
| C | Operating systems, embedded, libraries every language can call | Anything where memory-safety bugs are costly and you have a choice. See [C](c/README.md) |
| C++ | Large existing native code bases, games, performance-critical software | You want memory safety by construction. See [C++](cpp.md) |
| Rust | Performance-critical and embedded code with no runtime or garbage collector, as the Rust site puts it[^rust] | The team needs to be productive in days, not weeks. See [Rust](rust.md) |
| Zig | C-style control with explicit allocation; the Zig overview says Zig is also a C compiler[^zig] | You need a stable language today; it is pre-1.0. See [Zig](zig.md) |
| Go | Network services and command-line tools; its site pitches it for DevOps and site reliability work[^go] | You need rich type-level abstraction. See [Go](go/README.md) |
| Python | Scripting, data work, glue, fast prototypes | A hot loop in pure Python, or a deployment that cannot carry an interpreter. See [Python](python/README.md) |
| Java | Long-lived server systems on a mature runtime with a deep library ecosystem | You need a tiny footprint or instant start. See [Java and the JVM](java_and_the_jvm.md) |
| Kotlin | Android, and JVM code that wants nullable types and less ceremony than Java | Nothing in your stack touches the JVM or Android. See [Kotlin](kotlin.md) |
| C# | Applications on .NET, which Microsoft describes as a free, cross-platform, open-source developer platform for building many different types of applications[^dotnet] | You have no use for the .NET runtime. See [C# and .NET](csharp_and_dotnet.md) |
| Swift | Apple platforms; the Swift project describes it as general-purpose and says it can be used on Linux too[^swift] | Your targets are outside Apple's ecosystem and need broad library support. See [Swift](swift.md) |
| Ruby | Web applications and scripting where developer ergonomics matter most | CPU-bound or low-latency work. See [Ruby](ruby.md) |
| PHP | Server-rendered web, described by the PHP site as a general-purpose scripting language especially suited to web development[^php] | Anything outside the web. See [PHP](php.md) |
| Lua | Embedding in another program: its site calls it a lightweight, embeddable scripting language[^lua] | A large standalone application. See [Lua](lua.md) |
| TypeScript | Browsers and Node, with types layered on JavaScript | See [TypeScript's Type System](typescript/type_system.md) |

## Current versions

Versions move fast, so confirm them before depending on one. As of 2026-12-11, from each project's own site:

| Language | Latest stable | Note |
|---|---|---|
| Rust | 1.100.1[^rustv] | Editions are a separate axis; `cargo new` currently creates 2024 |
| C++ | C++23 is the current ISO standard; C++26 work is underway[^isocpp][^isostatus] | GCC 16 defaults to `-std=gnu++20`[^gcc16] |
| Zig | 0.17.1[^zigv] | Below 1.0 |
| Java | JDK 27 (GA 2026-09-15)[^jdk] | LTS releases are 8, 11, 17, 21 and 25 per Oracle; the next planned LTS is 29[^oracle] |
| Kotlin | 2.5.0 (2026-12-02)[^kotlinv] | |
| C# / .NET | .NET 11 (STS) and .NET 10 (LTS)[^dotnetv] | C# 15 is the newest language version the compiler accepts[^csv] |
| Swift | 6.4.3[^swiftv] | From the project's GitHub releases page |
| Ruby | 4.0.10[^rubyv] | |
| PHP | 8.6.0 (2026-11-19)[^phpv] | 8.4 reaches the end of active support on 2026-12-31 |
| Lua | 5.5.1 (2026-08-03)[^luav] | |

Go and Python are covered in their own sections ([Go](go/README.md), [Python versions and support](python/versions_and_support.md)).

## Perspectives on mixing languages

One view holds that a system is easier to maintain in a single language, because one toolchain, one set of people and one failure model apply. The other holds that a small, hot or safety-critical part is worth writing in a different language behind a narrow interface. Both are reasonable; the second costs you the boundary problems in [Calling Between Languages](calling_between_languages.md). Choose the second only when a measured need justifies the boundary.

## Habits that help

- Prototype the riskiest part in each candidate before committing.
- Write the decision down, with the constraints that drove it. See [Architecture Decisions and Diagrams](../architecture/architecture_decisions_and_diagrams.md).
- Adopt one new language at a time, on a small, low-stakes project.

## References

[^rust]: The Rust Project, *Rust Programming Language*, home page. https://www.rust-lang.org/ (accessed 2026-12-11).
[^zig]: Zig Software Foundation, *Overview*. https://ziglang.org/learn/overview/ (accessed 2026-12-11).
[^go]: The Go Authors, *The Go Programming Language*, home page. https://go.dev/ (accessed 2026-12-11).
[^dotnet]: Microsoft, *Download .NET*. https://dotnet.microsoft.com/en-us/download/dotnet (accessed 2026-12-11).
[^swift]: The Swift project, *About Swift*. https://www.swift.org/about/ (accessed 2026-12-11).
[^php]: The PHP Group, *PHP*, home page. https://www.php.net/ (accessed 2026-12-11).
[^lua]: PUC-Rio, *About Lua*. https://www.lua.org/about.html (accessed 2026-12-11).
[^rustv]: The Rust Project, *Rust Programming Language*, home page (Version 1.100.1). https://www.rust-lang.org/ (accessed 2026-12-11).
[^isocpp]: Standard C++ Foundation, *The Standard*. https://isocpp.org/std/the-standard (accessed 2026-12-11).
[^isostatus]: Standard C++ Foundation, *Current ISO C++ status*. https://isocpp.org/std/status (accessed 2026-12-11).
[^gcc16]: GCC project, *GCC 16 Release Series: Changes, New Features, and Fixes*. https://gcc.gnu.org/gcc-16/changes.html (accessed 2026-12-11).
[^zigv]: Zig Software Foundation, *Download*. https://ziglang.org/download/ (accessed 2026-12-11).
[^jdk]: OpenJDK, *JDK Project*. https://openjdk.org/projects/jdk/ (accessed 2026-12-11).
[^oracle]: Oracle, *Oracle Java SE Support Roadmap*. https://www.oracle.com/java/technologies/java-se-support-roadmap.html (accessed 2026-12-11).
[^kotlinv]: JetBrains, *Kotlin release process*, Kotlin Documentation. https://kotlinlang.org/docs/releases.html (accessed 2026-12-11).
[^dotnetv]: Microsoft, *Download .NET*, supported versions. https://dotnet.microsoft.com/en-us/download/dotnet (accessed 2026-12-11).
[^csv]: Microsoft, *C# language versioning*, Configure language version. https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/configure-language-version (accessed 2026-12-11).
[^swiftv]: The Swift project, *Releases*, swiftlang/swift on GitHub. https://github.com/swiftlang/swift/releases (accessed 2026-12-11).
[^rubyv]: Ruby core team, *Download Ruby*. https://www.ruby-lang.org/en/downloads/ (accessed 2026-12-11).
[^phpv]: The PHP Group, *PHP: Supported Versions*. https://www.php.net/supported-versions.php (accessed 2026-12-11).
[^luav]: PUC-Rio, *Lua: version history*. https://www.lua.org/versions.html (accessed 2026-12-11).
