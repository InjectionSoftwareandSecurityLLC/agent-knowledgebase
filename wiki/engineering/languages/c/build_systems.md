---
title: Build Systems for C
summary: How Make, CMake and Ninja build C projects, how header dependencies are tracked, how pkg-config finds libraries, and why every project should produce a compile_commands.json.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/c/makefile/SKILL.md
  - ../../../../skills/engineering/languages/c/project_conventions/SKILL.md
external: []
last_verified: 2026-12-11
---

# Build Systems for C

> **In short:** a C build system decides which files to recompile after a change and passes the right flags to each step. Make does this from rules you write; CMake generates the rules (for Make or Ninja) from a description of targets. Whatever the tool, it must track header dependencies, take its library flags from pkg-config or CMake packages, and write a `compile_commands.json` for editors and analysers.

C has no package manager or build tool of its own. The compiler builds one translation unit at a time ([Compilation and Linking](compilation_and_linking.md)), so something else has to know which object files are out of date, in what order to link them, and which flags each one needs. The general case for having a one-command build is made in [Build Automation](../../build_and_release/build_automation.md); this page is about the C-specific parts.

## Make

Make reads rules of the form *target: prerequisites*, followed by a recipe. If a target is older than any of its prerequisites, Make runs the recipe. Each recipe line must start with a tab.[^make] A few features do most of the work in a C Makefile:

| Feature | Meaning |
|---|---|
| `$@`, `$<`, `$^` | The target, the first prerequisite, all prerequisites[^make] |
| `%.o: %.c` | A pattern rule: how to build any `.o` from its `.c` |
| `CC`, `CFLAGS`, `CPPFLAGS`, `LDFLAGS`, `LDLIBS` | The conventional variables the built-in rules use, so users can override them from the command line[^make] |
| `\| dir` | An order-only prerequisite: must exist first, but its timestamp never triggers a rebuild[^make] |
| `.PHONY: clean` | `clean` is not a file; always run it. Also in POSIX `make`[^posixmake] |
| `-include file.d` | Include if present, silently skip if not[^make] |
| `.DELETE_ON_ERROR:` | Delete a half-written target if its recipe fails; the manual says this "is almost always what you want"[^make] |

### Header dependencies

The classic Make bug is a header change that doesn't trigger a rebuild, because no rule says `main.o` depends on `greet.h`. Compilers can write that information for you. `-MMD` writes a `.d` file listing the user headers each source file included, as a side effect of compiling it; `-MP` adds an empty rule for each header, so that deleting a header doesn't break the build.[^cpp] Including the `.d` files with `-include` closes the loop.

The script below writes a small Makefile with these pieces, builds, asks Make whether anything is stale, then edits the header and builds again:

<!-- check: run -->
```sh
mkdir -p src
printf '#pragma once\n#define GREETING "hello"\n' > src/greet.h
printf '#include <stdio.h>\n#include "greet.h"\nint main(void) { puts(GREETING); }\n' > src/main.c

# Recipe lines must start with a tab character.
printf '%s\n' \
  'CC      ?= cc' \
  'CFLAGS  ?= -std=c23 -Wall -Wextra -O2' \
  'CPPFLAGS += -MMD -MP' \
  'SRCS := $(wildcard src/*.c)' \
  'OBJS := $(SRCS:src/%.c=build/%.o)' \
  '' \
  'build/app: $(OBJS)' \
  '	$(CC) $(LDFLAGS) $^ $(LDLIBS) -o $@' \
  '' \
  'build/%.o: src/%.c | build' \
  '	$(CC) $(CPPFLAGS) $(CFLAGS) -c $< -o $@' \
  '' \
  'build:' \
  '	mkdir -p $@' \
  '' \
  '.PHONY: clean' \
  'clean:' \
  '	rm -rf build' \
  '' \
  '-include $(OBJS:.o=.d)' > Makefile

make -s && ./build/app
make -q && echo "up to date"               # -q: only ask whether anything is stale
sleep 1; printf '#pragma once\n#define GREETING "hi again"\n' > src/greet.h
make -s && ./build/app                     # the header change triggers a rebuild
```

<!-- check: output -->
```text
hello
up to date
hi again
```

GNU Make's current manual describes version 4.4.1.[^make] The `make` in macOS's developer tools on the machine behind this page reported GNU Make 3.81, which was enough for this Makefile; check the version before relying on features from the current manual.

`make -j` runs independent recipes in parallel. It only works if the rules list every dependency; a missing one shows up as a build that fails or produces stale output only sometimes.

## CMake

CMake describes *targets* (libraries and executables) and their requirements, then generates a build for another tool: Makefiles, Ninja files, or IDE projects. The current release is 4.5; CMake 4.0 removed compatibility with versions older than 3.5, so very old `cmake_minimum_required` lines now fail.[^cmake40]

Modern CMake attaches everything to targets with `target_*` commands, and each setting has a scope. `PRIVATE` applies only when building the target itself, `INTERFACE` only to targets that link to it, and `PUBLIC` to both.[^tid] A library's public header directory is `PUBLIC`; its warning flags are `PRIVATE`. When `app` links to `counter`, it picks up `counter`'s public include directory automatically.

<!-- check: run -->
```sh
mkdir -p src include/counter
cat > CMakeLists.txt <<'CM'
cmake_minimum_required(VERSION 3.25)
project(counter LANGUAGES C)

set(CMAKE_C_STANDARD 23)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS OFF)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

add_library(counter src/counter.c)
target_include_directories(counter PUBLIC include)
target_compile_options(counter PRIVATE -Wall -Wextra)

add_executable(app src/main.c)
target_link_libraries(app PRIVATE counter)
CM
printf '#pragma once\nint counter_next(void);\n' > include/counter/counter.h
printf '#include "counter/counter.h"\nstatic int n;\nint counter_next(void) { return ++n; }\n' > src/counter.c
printf '#include <stdio.h>\n#include "counter/counter.h"\nint main(void) { counter_next(); printf("%%d\\n", counter_next()); }\n' > src/main.c

cmake -S . -B build -DCMAKE_BUILD_TYPE=Release > /dev/null
cmake --build build > /dev/null
./build/app
test -f build/compile_commands.json && echo "compile_commands.json written"
```

<!-- check: output -->
```text
2
compile_commands.json written
```

A few settings to know:

- `CMAKE_C_STANDARD` accepts `23` from CMake 3.21;[^cstd] with `CMAKE_C_EXTENSIONS OFF` it asks for `-std=c23` rather than `-std=gnu23`.
- `CMAKE_BUILD_TYPE` (`Debug`, `Release`, `RelWithDebInfo`, `MinSizeRel`) applies to single-configuration generators such as Makefiles and Ninja; multi-config generators choose at build time instead.[^bt]
- `CMakePresets.json` in the project root records shared configure and build options, so everyone runs the same configuration.[^presets]
- `ctest` runs the tests registered with `add_test`.

## Ninja

Ninja is a small, fast build executor. Its manual says that where other build systems are high-level languages, "Ninja aims to be an assembler": its files are meant to be generated, for example by CMake with `cmake -G Ninja`, not written by hand.[^ninja] It reads C header dependencies from the depfiles compilers write.[^ninja]

## Finding libraries: pkg-config

An installed library ships a `.pc` file that records its compile and link flags. `pkg-config --cflags --libs libcurl` prints them, so a Makefile can use `CFLAGS += $(shell pkg-config --cflags libcurl)` and `LDLIBS += $(shell pkg-config --libs libcurl)` instead of hard-coding paths that differ between Linux distributions and Homebrew. Many systems now ship `pkgconf`, an implementation that its project describes as "a superset of the functionality provided by pkg-config from freedesktop.org".[^pkgconf] In CMake, `pkg_check_modules(CURL REQUIRED IMPORTED_TARGET libcurl)` from the FindPkgConfig module creates a target, `PkgConfig::CURL`, to link against.[^findpkg] Libraries that ship CMake package files are found with `find_package` instead.

## compile_commands.json

Editors, `clangd`, `clang-tidy` and other tools need to know exactly how each file is compiled. The JSON compilation database records that, one entry per source file; by convention the file is called `compile_commands.json` and lives at the top of the build directory.[^jcdb] CMake writes it when `CMAKE_EXPORT_COMPILE_COMMANDS` is on, for the Makefile and Ninja generators only.[^export] For plain Makefiles, the database page mentions Bear, a tool that intercepts compiler calls during a build.[^jcdb] clangd looks for the file in the source root or a `build/` directory; otherwise, link it there.[^clangd]

## Choosing

| Situation | A reasonable choice |
|---|---|
| One program, a handful of files, Unix only | A Makefile like the one above |
| A library others will consume, or Windows support | CMake, generating Ninja |
| An existing project | Whatever it already uses |

The trade-off is control against reach. A Makefile is transparent and has no dependencies, but portable dependency discovery, Windows builds and IDE integration are left to you. CMake brings all three, at the cost of a second language to learn.

## References

[^make]: Free Software Foundation, *GNU Make Manual*, edition 0.77 for GNU make 4.4.1, 2023 (sections Rule Syntax, Recipe Syntax, Automatic Variables, Types of Prerequisites, Including Other Makefiles, Variables Used by Implicit Rules, Special Built-in Target Names). https://www.gnu.org/software/make/manual/make.html (accessed 2026-12-11).
[^posixmake]: The Open Group, *make*, POSIX.1-2024 (IEEE Std 1003.1-2024). https://pubs.opengroup.org/onlinepubs/9799919799/utilities/make.html (accessed 2026-12-11).
[^cpp]: Free Software Foundation, *Using the GNU Compiler Collection*, Options Controlling the Preprocessor, `-MMD` and `-MP`. https://gcc.gnu.org/onlinedocs/gcc/Preprocessor-Options.html (accessed 2026-12-11).
[^cmake40]: Kitware, *CMake 4.0 Release Notes*, Deprecated and Removed Features. https://cmake.org/cmake/help/latest/release/4.0.html (accessed 2026-12-11).
[^tid]: Kitware, *target_include_directories*, CMake 4.5 documentation. https://cmake.org/cmake/help/latest/command/target_include_directories.html (accessed 2026-12-11).
[^cstd]: Kitware, *C_STANDARD*, CMake 4.5 documentation. https://cmake.org/cmake/help/latest/prop_tgt/C_STANDARD.html (accessed 2026-12-11).
[^bt]: Kitware, *CMAKE_BUILD_TYPE*, CMake 4.5 documentation. https://cmake.org/cmake/help/latest/variable/CMAKE_BUILD_TYPE.html (accessed 2026-12-11).
[^presets]: Kitware, *cmake-presets(7)*, CMake 4.5 documentation. https://cmake.org/cmake/help/latest/manual/cmake-presets.7.html (accessed 2026-12-11).
[^ninja]: The Ninja project, *The Ninja build system*, manual for v1.13.1. https://ninja-build.org/manual.html (accessed 2026-12-11).
[^pkgconf]: pkgconf project, *pkgconf* README. https://github.com/pkgconf/pkgconf (accessed 2026-12-11).
[^findpkg]: Kitware, *FindPkgConfig*, CMake 4.5 documentation. https://cmake.org/cmake/help/latest/module/FindPkgConfig.html (accessed 2026-12-11).
[^jcdb]: The Clang Team, *JSON Compilation Database Format Specification*. https://clang.llvm.org/docs/JSONCompilationDatabase.html (accessed 2026-12-11).
[^export]: Kitware, *CMAKE_EXPORT_COMPILE_COMMANDS*, CMake 4.5 documentation. https://cmake.org/cmake/help/latest/variable/CMAKE_EXPORT_COMPILE_COMMANDS.html (accessed 2026-12-11).
[^clangd]: The clangd project, *Getting started*, Project setup. https://clangd.llvm.org/installation (accessed 2026-12-11).
