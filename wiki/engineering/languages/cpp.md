---
title: C++
summary: "What C++ is, which standard is current, how RAII and smart pointers replace manual freeing, and what to turn on in the compiler and build system."
sensitivity: public
skills:
  - ../../../skills/engineering/languages/cpp_project/SKILL.md
  - ../../../skills/engineering/languages/learn_new_language/SKILL.md
external: []
last_verified: 2026-12-11
---

# C++

> **In short:** C++ is a compiled language that grew out of C and keeps almost all of it. It adds destructors, templates and a large standard library. Used with its resource-management idioms (RAII, smart pointers, containers) it avoids most manual memory handling. Used like C with classes, it has all of C's hazards and more. The current ISO standard is C++23.

C++ is governed by an ISO standard and implemented by several compilers (GCC and Clang among them), so *which C++* always means a standard version plus a compiler version. isocpp.org states that the current ISO standard is C++23, formally ISO/IEC 14882:2024,[^std] and its status page describes work on C++26 as underway.[^status] The GCC 16 release notes record that GCC 16 changed the default C++ language version from `-std=gnu++17` to `-std=gnu++20`, and that some C++26 features, such as reflection, are implemented.[^gcc] Clang accepts `-std=c++2c` for features beyond C++23.[^clang] Because defaults differ by compiler and version, a build should always say which standard it wants.

## Resources belong to objects

The central C++ idea is that an object's destructor runs when it goes out of scope, so the object can own a resource and release it automatically. The Core Guidelines open their resource section with this rule: manage resources automatically using resource handles and RAII.[^cg] Related rules in the same document say to avoid `malloc` and `free` (R.10), to use `unique_ptr` or `shared_ptr` to represent ownership (R.20), and to prefer `unique_ptr` unless ownership must be shared (R.21).[^cg]

The language guarantees an order that makes this predictable: objects with automatic storage that have been constructed in a scope are destroyed in the reverse order of their construction.[^stmt]

<!-- check: run -->
```cpp
#include <cstdio>
#include <memory>
#include <string>

struct Connection {
    explicit Connection(std::string name) : name_(std::move(name)) {
        std::printf("open %s\n", name_.c_str());
    }
    ~Connection() { std::printf("close %s\n", name_.c_str()); }
    Connection(const Connection &) = delete;
    Connection &operator=(const Connection &) = delete;

private:
    std::string name_;
};

int main() {
    Connection first("first");
    auto second = std::make_unique<Connection>("second");
    {
        auto tmp = std::make_unique<Connection>("tmp");
        std::puts("using tmp");
    }
    std::puts("leaving main");
    return 0;
}
```

<!-- check: output -->
```text
open first
open second
open tmp
using tmp
close tmp
leaving main
close second
close first
```

The copy operations are deleted so a connection cannot be duplicated and closed twice. `std::unique_ptr` is the owner that cannot be copied either, only moved. Nothing here calls `delete`. See [Memory Management Compared](memory_management_compared.md) for how this compares with Rust's ownership, which enforces similar rules in the compiler.

## What C++ shares with C

C++ keeps C's undefined behaviour: out-of-range access, signed overflow, use after free, and reading uninitialized memory are still undefined, and the optimizer may assume they never happen. Everything in [Undefined Behaviour in C](c/undefined_behavior.md), [Integers and Conversions](c/integers_and_conversions.md) and [Memory and Pointers](c/memory_and_pointers.md) applies. The sanitizers and warnings in [Warnings, Sanitizers and Static Analysis](c/warnings_sanitizers_and_static_analysis.md) work on C++ too; Clang documents AddressSanitizer as detecting problems such as use after free.[^asan]

## Errors

C++ has exceptions, and the Core Guidelines tell you to throw an exception to signal that a function can't perform its assigned task (E.2) and to develop an error-handling strategy early in a design (E.1).[^cg] Destructors and RAII are what make exceptions safe: cleanup runs as the stack unwinds. See [Error Handling Compared](error_handling_compared.md).

## Build and tools

- **Compile with the standard and warnings stated:** `clang++ -std=c++23 -Wall -Wextra`. See [Hardening Flags](c/hardening_flags.md) for the production flags.
- **CMake** is the usual cross-platform build generator; its documentation is at version 4.5.1 at the time of writing.[^cmake] For small projects a Makefile is enough; see [Make as a Task Runner](shell/make_as_a_task_runner.md) and [Build Systems](c/build_systems.md).
- **clang-tidy** is Clang's linter-style tool for finding bugs and style problems.[^tidy]
- **A language server** (clangd) gives editors completion and diagnostics; see [Language Servers and Editors](language_servers_and_editors.md).

## Traps

- **Copying where moving was meant.** Passing large objects by value copies them; use references, or `std::move` when giving up ownership. Do not rely on a moved-from object's value.
- **Raw owning pointers.** A function that returns a raw pointer does not say who frees it. The Core Guidelines' ownership rules exist to remove that ambiguity.[^cg]
- **Header-only templates and compile time.** Heavy template use makes builds slow and error messages long.
- **Calling C++ from other languages.** Expose a C interface with `extern "C"` for other languages to call, and keep exceptions inside C++. See [Calling Between Languages](calling_between_languages.md).

## References

[^std]: Standard C++ Foundation, *The Standard*. https://isocpp.org/std/the-standard (accessed 2026-12-11).
[^status]: Standard C++ Foundation, *Current ISO C++ status*. https://isocpp.org/std/status (accessed 2026-12-11).
[^gcc]: GCC project, *GCC 16 Release Series: Changes, New Features, and Fixes*. https://gcc.gnu.org/gcc-16/changes.html (accessed 2026-12-11).
[^clang]: LLVM project, *C++ Support in Clang*. https://clang.llvm.org/cxx_status.html (accessed 2026-12-11).
[^cg]: Bjarne Stroustrup and Herb Sutter (eds.), *C++ Core Guidelines*, sections R (Resource management) and E (Error handling). https://isocpp.github.io/CppCoreGuidelines/CppCoreGuidelines (accessed 2026-12-11).
[^stmt]: ISO C++ committee, *Working Draft, Standard for Programming Language C++*, [stmt.jump]. https://eel.is/c++draft/stmt.jump (accessed 2026-12-11).
[^asan]: LLVM project, *AddressSanitizer*, Clang documentation. https://clang.llvm.org/docs/AddressSanitizer.html (accessed 2026-12-11).
[^cmake]: Kitware and contributors, *CMake Reference Documentation*. https://cmake.org/cmake/help/latest/ (accessed 2026-12-11).
[^tidy]: LLVM project, *Clang-Tidy*, Extra Clang Tools. https://clang.llvm.org/extra/clang-tidy/ (accessed 2026-12-11).
