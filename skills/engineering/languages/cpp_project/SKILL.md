---
name: cpp_project
description: >
  Set up and write C++ so resources are owned by objects and mistakes are
  caught early: standard, CMake, warnings, sanitizers and ownership rules.
  Use whenever C++ is written, reviewed or added to a project.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/languages/cpp.md
  - ../../../../wiki/engineering/languages/memory_management_compared.md
  - ../../../../wiki/engineering/languages/c/undefined_behavior.md
  - ../../../../wiki/engineering/languages/c/warnings_sanitizers_and_static_analysis.md
external: []
---

# C++ Project

**Use this when:** C++ is written, changed or reviewed, or a C++ project is configured. Scope: universal, but an existing project's standard, style and build system win.

## Rules
- **Say the standard:** `-std=c++23` (or `CMAKE_CXX_STANDARD`); compilers differ in their defaults (GCC 16 changed its default to `-std=gnu++20`).
- **Warnings on and clean:** `-Wall -Wextra`, and `-Werror` in CI. Treat a new warning as a bug.
- **Objects own resources (RAII):** no manual `new`/`delete`, no `malloc`/`free`. Use `std::unique_ptr` for single ownership, `std::shared_ptr` only when ownership is truly shared, containers for sequences, `std::string` for text.
- **A raw pointer or reference never owns.** A function that returns a raw owning pointer is a defect.
- **Delete or define the copy operations** of a class that owns a resource.
- **Initialize every object when it is declared.**
- **Exceptions or not is a project decision made once.** Do not let exceptions cross a C interface; expose `extern "C"` with plain types.
- **Undefined behaviour is not tested away:** run the sanitizers (`-fsanitize=address,undefined`) on the test suite.

## Steps
1. Configure: `cmake -S . -B build -DCMAKE_EXPORT_COMPILE_COMMANDS=ON` (this writes `compile_commands.json` for clangd and clang-tidy).
2. Build: `cmake --build build`. Test: `ctest --test-dir build --output-on-failure`.
3. Sanitizer build: a second build directory with `-DCMAKE_CXX_FLAGS="-fsanitize=address,undefined -g"`; run the tests there.
4. Static analysis: `clang-tidy -p build file.cpp` for the files changed.
5. Small project, no CMake wanted: a Makefile; see the Make article and the C Makefile skill, using `CXX` and `CXXFLAGS`.

## Decisions
- If a library will be called from Go, Python or Rust → give it a C interface; see the calling-between-languages article.
- If a header-only template library makes builds slow → move code into a source file or explicit instantiation before reaching for precompiled headers.
- If a function needs "maybe a value" → `std::optional`; "value or error" → the project's chosen error style, applied consistently.
- If the project is C with a few C++ files → compile each language with its own standard flag.
- If unsure → grill the maintainer.
