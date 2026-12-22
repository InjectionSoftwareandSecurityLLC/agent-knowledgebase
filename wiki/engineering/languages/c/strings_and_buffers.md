---
title: Strings and Buffers in C
summary: What a C string is, why buffer overflows happen, which standard and POSIX functions copy, format and parse text safely, and how to detect truncation.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/c/memory_safety_review/SKILL.md
  - ../../../../skills/engineering/languages/c/library_api/SKILL.md
external: []
last_verified: 2026-12-11
---

# Strings and Buffers in C

> **In short:** a C string is an array of `char` ending in a null byte, and nothing records how big the array is. Every function that writes into a buffer therefore needs its size, and every caller needs to know what happens when the text doesn't fit. Prefer `snprintf` for building strings, check its return value for truncation, parse numbers with `strtol` and its full error checks, and never use `gets` or unbounded `strcpy`/`sprintf` on data you didn't write.

## The model

A string is "a contiguous sequence of characters terminated by and including the first null character"; its length is the number of bytes before that null.[^string] The array holding it can be larger, and usually is. The two numbers that matter, the length of the text and the capacity of the buffer, live in different places: one is found by scanning for the null, the other only the programmer knows.

That is why C string bugs come in two shapes:

- **Overflow:** writing more bytes than the buffer holds, because the size wasn't passed or wasn't checked.
- **Missing terminator:** a buffer full of characters with no null, so the next `strlen` or `printf("%s")` keeps reading past the end.

Both are undefined behaviour, and both are found by AddressSanitizer when a test reaches them ([Warnings, Sanitizers and Static Analysis](warnings_sanitizers_and_static_analysis.md)).

A string literal is an array too, but it may live in read-only memory: modifying one is undefined behaviour.[^literal] Point at literals with `const char *`.

## Copying and joining

| Function | Bounded? | Always terminates? | Reports truncation? | Notes |
|---|---|---|---|---|
| `strcpy`, `strcat`, `sprintf` | No | Yes | No | Safe only when the size is proven in advance |
| `strncpy` | Yes | **No** | No | Pads with nulls; leaves no terminator if the source is too long |
| `strncat` | Yes | Yes | No | `n` is the most to *append*, not the buffer size[^strncat] |
| `snprintf` | Yes | Yes (if `n > 0`) | Yes, by its return value | Standard C since C99[^c99] |
| `strlcpy`, `strlcat` | Yes | If there is room | Yes, by return value | POSIX.1-2024; glibc 2.38 and later |
| `memcpy` | Yes | Not its job | No | For bytes with a known length |

`strncpy` is the famous trap. It copies at most `n` characters and pads with nulls if the source is shorter, but when the source is `n` characters or longer it stops without writing a null.[^strncpy] It was made for fixed-width fields, not for strings:

<!-- check: fails -->
```c
#include <stdio.h>
#include <string.h>

int main(void) {
    char code[4];
    strncpy(code, "ABCDEF", sizeof code);   /* copies 4 bytes, no terminating null */
    printf("%zu\n", strlen(code));          /* reads past the end of code */
}
```

Built with AddressSanitizer, this stops with a `stack-buffer-overflow` report at the `strlen`.

`snprintf` is the general answer. It writes at most `n - 1` characters plus a null, and returns how many characters the *whole* output would have needed. The standard spells out the test: the output was written completely "if and only if the returned value is both nonnegative and less than n".[^snprintf] The same return value tells you how big a buffer to allocate for a second try.

`strlcpy` and `strlcat` came from OpenBSD and are now in POSIX.1-2024 and in glibc from version 2.38.[^strlcpy3] `strlcpy` returns the length of the source, so truncation happened if the result is at least the buffer size.[^posixstrlcpy] The Linux manual page points out a cost: they read the whole source string even when they copy only a little of it.[^strlcpy3]

`gets` was removed from the standard in C11, because it cannot be told the buffer size.[^c11] Use `fgets`, which reads at most one less than the size it is given and keeps the newline,[^fgets] or POSIX `getline`, which allocates and grows the buffer for you.[^getline]

## Parsing numbers

`atoi` gives no way to detect an error. `strtol` and its relatives do, but only if all three checks are made: that some digits were read (`end != s`), that nothing unexpected follows them (`*end == '\0'`, or whatever your format allows), and that the value was in range (`errno == ERANGE`). When no conversion can be performed, the function returns zero and sets the end pointer back to the start; when the value is out of range, it returns `LONG_MIN` or `LONG_MAX` and stores `ERANGE` in `errno`.[^strtol] Because `errno` is only ever set, never cleared, by library functions,[^errno] set it to zero before the call.

This program builds a bounded copy that reports truncation, and a parser that rejects every malformed input:

<!-- check: run -->
```c
#include <errno.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>

/* Copy src into dst (capacity cap). Returns false if it had to truncate. */
static bool copy_str(char *dst, size_t cap, const char *src) {
    int n = snprintf(dst, cap, "%s", src);
    return n >= 0 && (size_t)n < cap;
}

/* Parse a whole string as an int in [lo, hi]. */
static bool parse_int(const char *s, int lo, int hi, int *out) {
    char *end;
    errno = 0;
    long v = strtol(s, &end, 10);
    if (end == s || *end != '\0')   /* no digits, or trailing junk */
        return false;
    if (errno == ERANGE || v < lo || v > hi)
        return false;
    *out = (int)v;
    return true;
}

int main(void) {
    char name[8];
    bool fit = copy_str(name, sizeof name, "configuration");
    printf("fit=%d name=\"%s\"\n", fit, name);

    const char *inputs[] = {"8080", "80x", "", "99999999999", "-1"};
    for (size_t i = 0; i < sizeof inputs / sizeof inputs[0]; i++) {
        int port;
        if (parse_int(inputs[i], 1, 65535, &port))
            printf("\"%s\" -> %d\n", inputs[i], port);
        else
            printf("\"%s\" -> rejected\n", inputs[i]);
    }
}
```

<!-- check: output -->
```text
fit=0 name="configu"
"8080" -> 8080
"80x" -> rejected
"" -> rejected
"99999999999" -> rejected
"-1" -> rejected
```

## Carrying the length with the data

Most overflow bugs disappear when a buffer never travels without its size. Two habits do most of the work:

- **Pass `(pointer, length)` pairs**, or a small struct such as `struct { char *data; size_t len, cap; }`, rather than a bare `char *`. Then the length is known without scanning, and embedded null bytes are possible.
- **Size from the destination, not the source:** `snprintf(dst, sizeof dst, ...)` works only where `dst` is an array in scope; once it has become a pointer, `sizeof` gives the pointer's size ([Memory and Pointers](memory_and_pointers.md)). Pass the capacity explicitly.

## C23 changes worth knowing

- `strdup` and `strndup` joined the standard library from POSIX, so a portable program can rely on them.[^c23]
- `strchr`, `strstr`, `memchr` and similar searches became type-generic macros that preserve `const`: searching a `const char *` returns a `const char *`.[^c23]
- `memset_explicit` clears memory in a way the optimiser must not remove, for wiping passwords and keys; the standard's footnote says the store is meant to happen "regardless of optimizations", unlike `memset`.[^memset]
- `u8"..."` literals are always UTF-8, and `u8` character constants were added.[^c23]

## Text is bytes

C's `char` functions count bytes, not characters. `strlen("é")` is 2 in UTF-8, and `toupper` works on single bytes in the current locale. Code that truncates a UTF-8 string at an arbitrary byte can cut a character in half, so truncation for display needs a UTF-8-aware routine or library.

## References

[^string]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §7.1.1 Definitions of terms, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^literal]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §6.4.5 String literals, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^strncpy]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §7.26.2.5 The strncpy function, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^snprintf]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §7.23.6.5 The snprintf function, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^strlcpy3]: The Linux man-pages project, *strlcpy(3)*, Linux manual page, HISTORY and BUGS. https://man7.org/linux/man-pages/man3/strlcpy.3.html (accessed 2026-12-11).
[^posixstrlcpy]: The Open Group, *strlcat, strlcpy*, POSIX.1-2024 (IEEE Std 1003.1-2024). https://pubs.opengroup.org/onlinepubs/9799919799/functions/strlcpy.html (accessed 2026-12-11).
[^c11]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, Annex M.4 Third Edition, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^fgets]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §7.23.7.2 The fgets function, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^getline]: The Open Group, *getdelim, getline*, POSIX.1-2024 (IEEE Std 1003.1-2024). https://pubs.opengroup.org/onlinepubs/9799919799/functions/getline.html (accessed 2026-12-11).
[^strtol]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §7.24.1.7 The strtol, strtoll, strtoul, and strtoull functions, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^errno]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §7.5 Errors, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^c23]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, Annex M.2 Fifth Edition, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^c99]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, Annex M.5 Second Edition, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^strncat]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §7.26.3.2 The strncat function, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^memset]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §7.26.6.2 The memset_explicit function, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
