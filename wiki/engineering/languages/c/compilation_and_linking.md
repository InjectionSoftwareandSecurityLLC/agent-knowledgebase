---
title: Compilation and Linking in C
summary: How C source becomes a program, from translation units and headers to object files, symbols, static and shared libraries, and the errors each stage produces.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/c/project_conventions/SKILL.md
  - ../../../../skills/engineering/languages/c/library_api/SKILL.md
external: []
last_verified: 2026-12-11
---

# Compilation and Linking in C

> **In short:** each `.c` file is compiled on its own into an object file; the linker then joins the object files and libraries by matching names. Headers only declare things, `static` keeps a name private to its file, and every name that other files use must be defined exactly once in the whole program.

A C program is built in two stages that know very little about each other. The compiler sees one file at a time and trusts every declaration it is given. The linker sees only names and addresses, never types. Most confusing build errors come from forgetting which stage you are talking to.

## Translation units

The standard calls a source file plus everything it pulls in with `#include` a *preprocessing translation unit*; after preprocessing it is a *translation unit*, and translated units "may be preserved individually or in libraries".[^phases] The last of the standard's translation phases is the one we call linking: external references are resolved and library components are joined to the program.[^phases]

So `#include` is plain text insertion. A header is useful because it lets several translation units see the same declarations, which keeps them consistent; it has no special status for the linker. Two habits follow:

- **Headers declare, source files define.** `int counter_next(void);` belongs in the header; its body belongs in exactly one `.c` file.
- **Include guards** (`#ifndef COUNTER_H` / `#define COUNTER_H` / `#endif`) stop a header's contents being seen twice in one translation unit.

## Linkage: which names the linker sees

Every name at file scope has *linkage*. The standard defines three kinds: external, internal and none.[^linkage] A file-scope object declared `static` or `constexpr`, or a function declared `static`, has internal linkage; a function declared with no storage class behaves as if it were declared `extern`.[^linkage] With external linkage, every declaration across the whole program means the same object or function; with internal linkage, the name is private to its translation unit.[^linkage]

The rule that drives linker errors is in §6.9: an identifier with external linkage that is actually used must have "exactly one external definition" somewhere in the entire program.[^extdef] Zero definitions gives *undefined symbol*; two gives *duplicate symbol*.

A classic way to get two is to write `int limit = 10;` in a header instead of `extern int limit;`. Older GCC releases quietly merged such variables; GCC 10 changed the default to `-fno-common`, after which, in GCC's words, "a linker error will now be reported".[^gcc10]

## A worked build

This script builds a two-file program the long way, so each stage is visible: compile each file to an object file, bundle one into a static library with `ar`, link, then list the object's exported symbols with `nm -g`.

<!-- check: run -->
```sh
cat > counter.h <<'C'
#ifndef COUNTER_H
#define COUNTER_H
int counter_next(void);
#endif
C
cat > counter.c <<'C'
#include "counter.h"

static int count;                 /* internal linkage: invisible to other files */
static int step(void) { return 1; }

int counter_next(void) { count += step(); return count; }
C
cat > main.c <<'C'
#include <stdio.h>
#include "counter.h"

int main(void) {
    counter_next();
    printf("%d\n", counter_next());
}
C
cc -std=c23 -Wall -Wextra -c counter.c      # counter.o
cc -std=c23 -Wall -Wextra -c main.c         # main.o
ar rcs libcounter.a counter.o               # a static library is an archive of .o files
cc main.o -L. -lcounter -o app              # link
./app
nm -g counter.o
```

<!-- check: output -->
```text
2
0000000000000000 T _counter_next
```

This output is from macOS, where the object format adds a leading underscore to C names; on Linux the same symbol is listed as `counter_next`. Only `counter_next` is exported: `count` and `step` are `static`, so no other file can reach them, and they cannot collide with a `count` elsewhere.

Two definitions of one external name fail at the link step, not at compile time, because each file compiled cleanly on its own:

<!-- check: fails -->
```sh
printf 'int limit = 10;\n' > a.c
printf 'int limit = 20;\nint main(void) { return limit; }\n' > b.c
cc -c a.c && cc -c b.c
cc a.o b.o -o app        # two external definitions of limit: the link fails
```

## Static libraries

A static library (`.a`) is an archive of object files. The linker copies in only the members that resolve a name it still needs. With GNU ld, order matters: the linker "will search an archive only once, at the location where it is specified on the command line".[^ld] A library that appears before the object files that need it is searched too early and contributes nothing, so libraries go after the objects that use them. Libraries that need each other can be wrapped in `--start-group` … `--end-group`, which searches them repeatedly until no new undefined references appear.[^ld] Apple's linker accepted `-lcounter` before `main.o` when tried on macOS, but a build meant to work on Linux should not rely on that.

## Shared libraries

A shared library (`.so` on Linux, `.dylib` on macOS) is linked when the program starts, not copied into it. GCC builds one with `-shared`, and its manual says to pass the same code-model option used when compiling, such as `-fPIC`.[^gcclink] On Linux the library records its *soname*, the name programs ask for at run time, through the linker's `-soname` option.[^ld]

At start-up the dynamic loader finds each needed library. For a name without a slash, Linux's `ld.so` looks in `DT_RPATH` (if there is no `DT_RUNPATH`), then `LD_LIBRARY_PATH`, then `DT_RUNPATH`, then its cache and the default directories.[^ldso] `LD_LIBRARY_PATH` is ignored for programs running in secure-execution mode, such as set-user-ID programs.[^ldso]

Inspecting dependencies has a trap. The `ldd` manual warns that some versions may run the program, so "you should never employ ldd on an untrusted executable"; it suggests `objdump -p /path/to/program | grep NEEDED` instead.[^ldd] On macOS, `otool -L` lists a binary's libraries.

### Exporting less

By default every non-`static` function in a shared library is exported. GCC's `-fvisibility=hidden` flips that, and the manual recommends it: hidden-by-default "can very substantially improve linking and load times", produces better code and "prevent[s] symbol clashes"; public functions are then marked `__attribute__ ((visibility("default")))`.[^vis] This is how a library keeps its internal helpers out of its ABI (see [Structs, Alignment and ABI](structs_alignment_and_abi.md)).

## Reading the errors

| Message | Stage | Usual cause |
|---|---|---|
| `implicit declaration of function` | Compile | Missing `#include` or prototype; an error, not a warning, in GCC 14 and later[^gcc14] |
| `undefined reference to` / `Undefined symbols` | Link | Definition not compiled in, library missing, or library listed before its users |
| `multiple definition of` / `duplicate symbol` | Link | A variable defined (not declared `extern`) in a header, or two files defining one function |
| `cannot open shared object file` | Run time | The loader can't find a `.so`: check its search path |

The first row changed recently. GCC 14 turned several old permissive behaviours into errors, including implicit function declarations and implicit `int`, as its porting guide explains.[^gcc14] Code that only built because the compiler guessed a function's type now has to include the right header.

## Trade-offs

Static linking gives one self-contained file and no loader surprises, but every program carries its own copy of the library, and a security fix means relinking everything. Shared libraries let one update fix every program at once, at the cost of a run-time dependency and an ABI that has to stay compatible. For small tools, static linking of your own code with shared system libraries is the usual middle ground; the choice of build tool is covered in [Build Systems for C](build_systems.md).

## References

[^phases]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §5.1.1.1 Program structure and §5.1.1.2 Translation phases, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^linkage]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §6.2.2 Linkages of identifiers, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^extdef]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §6.9 External definitions, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^gcc10]: GCC Team, *Porting to GCC 10*, Default to -fno-common. https://gcc.gnu.org/gcc-10/porting_to.html (accessed 2026-12-11).
[^ld]: Free Software Foundation, *LD: Command-line Options* (`-l`, `-soname`, `--start-group`). https://sourceware.org/binutils/docs/ld/Options.html (accessed 2026-12-11).
[^gcclink]: Free Software Foundation, *Using the GNU Compiler Collection*, Options for Linking. https://gcc.gnu.org/onlinedocs/gcc/Link-Options.html (accessed 2026-12-11).
[^ldso]: The Linux man-pages project, *ld.so(8)*, Linux manual page. https://man7.org/linux/man-pages/man8/ld.so.8.html (accessed 2026-12-11).
[^ldd]: The Linux man-pages project, *ldd(1)*, Linux manual page. https://man7.org/linux/man-pages/man1/ldd.1.html (accessed 2026-12-11).
[^vis]: Free Software Foundation, *Using the GNU Compiler Collection*, Options for Code Generation Conventions, `-fvisibility`. https://gcc.gnu.org/onlinedocs/gcc/Code-Gen-Options.html (accessed 2026-12-11).
[^gcc14]: GCC Team, *Porting to GCC 14*, Certain warnings are now errors. https://gcc.gnu.org/gcc-14/porting_to.html (accessed 2026-12-11).
