---
title: Memory Safety and Languages
summary: What memory-safety bugs are, which languages prevent them and where each one's guarantees stop, and how to reduce the risk in C and C++ with bounds-aware code, compiler hardening and sanitizers.
sensitivity: public
skills:
  - ../../../skills/engineering/secure_coding/secure_code_review/SKILL.md
external: []
last_verified: 2026-12-11
---

# Memory Safety and Languages

> **In short:** Memory-safety bugs let a program read or write memory it does not own. Languages with bounds checking and managed memory (Go, Python, Rust and others) turn most of these into a clean crash or an exception, but each has an escape hatch. In C and C++ the discipline is on you: track sizes explicitly, compile with hardening flags, run sanitizers in test, and fuzz.

## The bug classes

The 2025 CWE Top 25 ranks out-of-bounds write (CWE-787) fifth and use after free (CWE-416) seventh, with out-of-bounds read (CWE-125) also in the list.[^cwe] An out-of-bounds write puts attacker-influenced bytes past the end of a buffer; use after free uses memory after it has been returned to the allocator and possibly given to something else; an out-of-bounds read can disclose neighbouring data. All three are about the program's idea of an object's size or lifetime differing from reality.

Many other well-known classes, injection, XSS and missing authorization among them, appear above them in the same list,[^cwe] which is a reminder not to spend all the effort here. But memory errors are the class that a language can eliminate wholesale.

## What a memory-safe language gives you

CISA and the NSA published joint guidance on memory-safe languages (MSLs) in June 2025, identifying the main obstacles to adopting them and practical ways through, and recommending language-level protections, library support, tooling and developer training.[^cisa] CISA's separate guidance on memory-safe roadmaps describes how software manufacturers can move to MSLs to eliminate memory-safety vulnerabilities, treating it as a Secure by Design practice.[^roadmap]

"Memory safe" is a property with limits. Know where each language's guarantees end:

| Language | What is checked | Where it stops |
|---|---|---|
| Go | An out-of-range array or slice index causes a run-time panic[^spec] | Package `unsafe` steps around the type safety of Go programs;[^unsafe] data races on multi-word values such as slices, interfaces and strings can lead to arbitrary memory corruption in most implementations[^mem] |
| Python | A subscript out of range raises `IndexError`[^pyexc] | `ctypes`: erroneous C library calls can produce segmentation faults[^ctypes] |
| C, C++ | Nothing by default | Everything |

For Go, the memory model adds that a program with a data race is more constrained than in C and C++: reads of word-sized values must see a value actually written, and the language does not give "any behaviour" to a racy program,[^mem] but races on multi-word values remain a real hazard. Run tests with the race detector (`go test -race`).

<!-- check: fails -->
```go
package main

import "fmt"

func main() {
	buf := make([]byte, 4)
	i := 10
	fmt.Println(buf[i]) // panics: index out of range, not memory corruption
}
```

In C that same read would silently access whatever lies past the buffer.

## Writing C that resists overflow

Prefer APIs that take a size and report truncation, and handle the "did not fit" case. This function either copies the whole name or reports failure and leaves an empty string:

<!-- check: run -->
```c
#include <stdio.h>
#include <string.h>

/* Copies src into dst (size dst_size), always terminated. Returns 0 on
 * success and -1 if src did not fit, in which case dst is left empty. */
static int copy_name(char *dst, size_t dst_size, const char *src) {
    size_t len = strlen(src);
    if (dst_size == 0 || len >= dst_size) {
        if (dst_size > 0) dst[0] = '\0';
        return -1;
    }
    memcpy(dst, src, len + 1);
    return 0;
}

int main(void) {
    char name[8];
    printf("%d\n", copy_name(name, sizeof name, "ada"));
    printf("%s\n", name);
    printf("%d\n", copy_name(name, sizeof name, "a name much longer than eight"));
    printf("[%s]\n", name);
    return 0;
}
```

<!-- check: output -->
```text
0
ada
-1
[]
```

The vulnerable counterpart is a fixed buffer with an unbounded copy:

<!-- check: skip: deliberately overflows a buffer; compiled with clang -fsanitize=address by hand, which aborted with stack-buffer-overflow -->
```c
#include <stdio.h>
#include <string.h>

int main(void) {
    char name[8];
    strcpy(name, "a name much longer than eight");
    printf("%s\n", name);
    return 0;
}
```

Built with `-fsanitize=address`, that program aborts with a `stack-buffer-overflow` report naming the write and its line; compiled without it, the behaviour is undefined.

## Hardening what you cannot rewrite

The OpenSSF Best Practices Working Group publishes a compiler-options guide for C and C++. Its recommended baseline for GCC and Clang includes:[^openssf]

```text
-O2 -Wall -Wformat -Wformat=2 -Wconversion -Wimplicit-fallthrough
-Werror=format-security
-U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=3
-D_GLIBCXX_ASSERTIONS
-fstrict-flex-arrays=3
-fstack-clash-protection -fstack-protector-strong
-Wl,-z,nodlopen -Wl,-z,noexecstack
-Wl,-z,relro -Wl,-z,now
```

Read the guide for what each flag costs and for the options that depend on compiler version; it also lists extra flags for particular situations.[^openssf] Two of its caveats are worth knowing. Sanitizers (AddressSanitizer and friends) are for debug and test builds: they are too costly for release builds, they cannot prove the absence of bugs, and they should not be used for production hardening, especially in set-user-ID binaries.[^openssf] It describes fuzz testing, run with sanitizers, as a common way to find conditions that trigger memory bugs.[^openssf]

Compiler flags make exploitation harder and catch some bugs; they do not make C memory safe.

## Perspectives

**Rewrite or harden?** CISA and the NSA advocate planning a move to memory-safe languages, with a published roadmap.[^roadmap][^cisa] The OpenSSF guide addresses people who will keep writing C and C++ and want hardened builds.[^openssf] These are not exclusive: a common path is new components in a memory-safe language, hardened builds and fuzzing for the C that remains, and a boundary (a small, well-tested interface) where the two meet. Which parts to move first is a project decision; the guidance names obstacles (library support, tooling, training), not a universal order.[^cisa]

## Traps that really bite

- **`unsafe` as "just performance".** Packages that import it are outside the type-safety guarantee,[^unsafe] so review them like C.
- **Ignoring the race detector.** Races on multi-word values are the way a Go program can corrupt memory.[^mem]
- **Sanitizers in production builds.** The OpenSSF guide advises against it.[^openssf]
- **Believing a memory-safe language removes injection, XSS and access-control bugs.** It removes one class; the others are covered in the rest of this section.

## References

[^cwe]: The MITRE Corporation, *2025 CWE Top 25 Most Dangerous Software Weaknesses*. https://cwe.mitre.org/top25/archive/2025/2025_cwe_top25.html (accessed 2026-12-11).
[^cisa]: Cybersecurity and Infrastructure Security Agency and National Security Agency, *Memory Safe Languages: Reducing Vulnerabilities in Modern Software Development*, 24 June 2025. https://www.cisa.gov/resources-tools/resources/memory-safe-languages-reducing-vulnerabilities-modern-software-development (accessed 2026-12-11).
[^roadmap]: Cybersecurity and Infrastructure Security Agency, *The Case for Memory Safe Roadmaps*. https://www.cisa.gov/resources-tools/resources/case-memory-safe-roadmaps (accessed 2026-12-11).
[^spec]: The Go Authors, *The Go Programming Language Specification*, Index expressions. https://go.dev/ref/spec (accessed 2026-12-11).
[^pyexc]: Python Software Foundation, *Built-in Exceptions*, IndexError, Python documentation. https://docs.python.org/3/library/exceptions.html (accessed 2026-12-11).
[^unsafe]: The Go Authors, *Package unsafe*. https://pkg.go.dev/unsafe (accessed 2026-12-11).
[^mem]: The Go Authors, *The Go Memory Model*. https://go.dev/ref/mem (accessed 2026-12-11).
[^ctypes]: Python Software Foundation, *ctypes: A foreign function library for Python*, Python documentation. https://docs.python.org/3/library/ctypes.html (accessed 2026-12-11).
[^openssf]: OpenSSF Best Practices Working Group, *Compiler Options Hardening Guide for C and C++*. https://best.openssf.org/Compiler-Hardening-Guides/Compiler-Options-Hardening-Guide-for-C-and-C++.html (accessed 2026-12-11).
