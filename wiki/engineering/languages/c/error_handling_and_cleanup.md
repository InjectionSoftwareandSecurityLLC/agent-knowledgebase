---
title: Error Handling and Cleanup in C
summary: How C code reports failure (return codes, errno, out-parameters), how to release resources on every path with a single exit, and what C23 and the coming defer feature add.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/c/project_conventions/SKILL.md
  - ../../../../skills/engineering/languages/c/library_api/SKILL.md
external: []
last_verified: 2026-12-11
---

# Error Handling and Cleanup in C

> **In short:** C has no exceptions. A function reports failure through its return value, and the caller must check it. Each function that acquires resources releases them on every path, most clearly with one exit block reached by `goto`. Library errors are usually reported through `errno`, which is only meaningful right after a call that failed.

## How a function says it failed

C programs use a handful of conventions, and a codebase should pick one per layer and stick to it:

| Convention | Looks like | Used by |
|---|---|---|
| Sentinel return, details in `errno` | `-1`, or `NULL`, then read `errno` | Most of POSIX and the C library |
| Error code as the return value | `int err = f(...); if (err) ...` | Libraries that want thread-safe, self-contained errors |
| `bool` success plus out-parameters | `bool parse(const char *s, int *out)` | Small helpers where the reason doesn't matter |
| Error object or code plus message buffer | `f(..., char *errbuf, size_t len)` | Libraries whose callers want text |

Whichever is used, the result has to be checked. C23 adds the `[[nodiscard]]` attribute for functions whose result must not be ignored;[^nodiscard] with warnings as errors, ignoring it stops the build:

<!-- check: fails -->
```c
#include <stdlib.h>

[[nodiscard]] int save_settings(const char *path);
int save_settings(const char *path) { return path == nullptr ? -1 : 0; }

int main(void) {
    save_settings("settings.conf");   /* result ignored: warning, so an error under -Werror */
    return EXIT_SUCCESS;
}
```

## errno

`errno` is an integer the library sets when something fails. Three rules from the standard govern it:[^errno]

- It is zero at program start-up, and **no library function ever sets it to zero**.
- A library function may set it to a nonzero value even when nothing failed, unless its description says otherwise.
- So it means something only right after a call that *reported* failure through its return value. To use it with functions such as `strtol` that have no separate failure value, set `errno = 0` before the call.

POSIX makes `errno` thread-local, so threads don't overwrite each other's value.[^posixerrno] It is still overwritten by the very next library call in the same thread, including calls inside your own error-handling code (`fprintf` to log the error may change it). Save it to a local variable first.

Turning a code into text: `perror("open config")` prints the message for the current `errno`; `strerror(err)` returns it as a string. POSIX allows `strerror` not to be thread-safe and provides `strerror_l`, which is required to be, and `strerror_r`.[^strerror]

## One exit, cleaned up in reverse

A function that opens a file, allocates a buffer and then fails halfway has to release exactly what it acquired so far. Repeating the cleanup at every `return` invites leaks when a step is added later. The common C answer is a single exit with labels, reached by `goto`. The Linux kernel's coding style recommends it for functions that exit from several places with shared cleanup, and asks for labels that say what they do, such as `out_free_buffer:`, rather than `err1:` and `err2:`.[^kernel]

The labels run in reverse order of acquisition, so jumping to one releases everything acquired before the failure point and nothing after. This function reads a whole file; note how ownership of the buffer passes to the caller only on success, and how `buf = nullptr` stops the shared exit path from freeing it:

<!-- check: run -->
```c
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* Read a whole file into a new buffer. On success returns 0 and the caller
   owns *out (free it). On failure returns an errno value and *out is unchanged. */
static int read_file(const char *path, char **out, size_t *len) {
    int err = 0;
    char *buf = nullptr;
    FILE *f = fopen(path, "rb");
    if (f == nullptr)
        return errno;

    if (fseek(f, 0, SEEK_END) != 0) { err = errno; goto out_close; }
    long size = ftell(f);
    if (size < 0) { err = errno; goto out_close; }
    rewind(f);

    buf = malloc((size_t)size + 1);
    if (buf == nullptr) { err = ENOMEM; goto out_close; }
    if (fread(buf, 1, (size_t)size, f) != (size_t)size) { err = EIO; goto out_free; }
    buf[size] = '\0';

    *out = buf;            /* ownership passes to the caller */
    *len = (size_t)size;
    buf = nullptr;

out_free:
    free(buf);             /* free(NULL) is a no-op */
out_close:
    fclose(f);             /* read-only: nothing to lose if this fails */
    return err;
}

int main(void) {
    FILE *f = fopen("note.txt", "w");
    if (f == nullptr) {
        perror("open note.txt");
        return EXIT_FAILURE;
    }
    bool wrote = fputs("hello, file\n", f) != EOF;
    if (fclose(f) != 0 || !wrote) {    /* buffered write errors can surface at fclose */
        perror("write note.txt");
        return EXIT_FAILURE;
    }

    char *text;
    size_t len;
    int err = read_file("note.txt", &text, &len);
    if (err == 0) {
        printf("read %zu bytes: %s", len, text);
        free(text);
    }
    err = read_file("missing.txt", &text, &len);
    if (err != 0)
        printf("missing.txt: %s\n", strerror(err));
    return EXIT_SUCCESS;
}
```

<!-- check: output -->
```text
read 12 bytes: hello, file
missing.txt: No such file or directory
```

Some rules that come out of this pattern:

- **Initialise every resource variable** to an "empty" value (`nullptr`, `-1`) at the top, so the cleanup code can tell what to release.
- **Make release functions accept "empty"**. `free(NULL)` already does nothing;[^free] write your own `thing_free` the same way.
- **Check `fclose` (and `close`) on files you wrote.** Data buffered by `stdio` is written at close time, so a full disk may first show up there. The Linux `close(2)` page notes that write errors can be reported only at the final close and suggests calling `fsync` first when the data must be safely on disk; it also warns that retrying `close` after a failure is wrong, because the descriptor number may already have been reused.[^close]
- **Don't jump into a variable's scope.** A `goto` must not skip over the declaration of a variable-length array; declare such things before the first `goto`.[^goto]

## Compiler-assisted cleanup

GCC and Clang support `__attribute__((cleanup(fn)))` on a local variable: `fn` is called with a pointer to the variable when it goes out of scope, and several such variables are cleaned up in reverse order of definition.[^cleanup] It is an extension, so code that must build with other compilers can't rely on it.

The standards committee is working on a portable version. WG14 lists Technical Specification 25755, "defer, a mechanism for general purpose, lexical scope-based undo".[^ts] Clang has early support behind `-fdefer-ts`,[^clangdefer] and the Homebrew build of Clang 23 on the machine behind this page accepted `defer` with `-std=c2y -fdefer-ts` after including `<stddefer.h>`. It is not part of C23, so treat it as experimental.

## Asserts are for bugs, not errors

`assert(expr)` checks a condition that should be impossible if the program is correct, and aborts with a message when it is false. Defining `NDEBUG` before including `<assert.h>` removes the checks entirely.[^assert] So an `assert` must never guard against bad input, a missing file or a failed allocation: in a release build built with `-DNDEBUG` the check is gone. For conditions known at compile time, C23's `static_assert` (now a keyword, and usable with one argument) fails the build instead.[^c23]

## Out of memory

Whether to check every `malloc` is a real decision. On Linux the default overcommit policy means `malloc` rarely returns null and the process may instead be killed later when memory runs out,[^malloc3] so some programs abort on allocation failure through a wrapper. A library, though, can't know its caller's policy, which is an argument for returning an error and letting the application decide.

## References

[^nodiscard]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §6.7.13.3 The nodiscard attribute, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^errno]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §7.5 Errors, paragraph 3 and footnote 237, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^posixerrno]: The Open Group, *<errno.h>*, POSIX.1-2024 (IEEE Std 1003.1-2024). https://pubs.opengroup.org/onlinepubs/9799919799/basedefs/errno.h.html (accessed 2026-12-11).
[^strerror]: The Open Group, *strerror, strerror_l, strerror_r*, POSIX.1-2024 (IEEE Std 1003.1-2024). https://pubs.opengroup.org/onlinepubs/9799919799/functions/strerror.html (accessed 2026-12-11).
[^kernel]: The Linux kernel documentation, *Linux kernel coding style*, section 7, Centralized exiting of functions. https://docs.kernel.org/process/coding-style.html (accessed 2026-12-11).
[^free]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §7.24.3.3 The free function, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^close]: The Linux man-pages project, *close(2)*, Linux manual page, NOTES. https://man7.org/linux/man-pages/man2/close.2.html (accessed 2026-12-11).
[^goto]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §6.8.7.2 The goto statement, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^cleanup]: Free Software Foundation, *Using the GNU Compiler Collection*, Common Attributes, `cleanup`. https://gcc.gnu.org/onlinedocs/gcc/Common-Attributes.html (accessed 2026-12-11).
[^ts]: ISO/IEC JTC1/SC22/WG14, *Project status and milestones*. https://www.open-std.org/jtc1/sc22/wg14/www/projects (accessed 2026-12-11).
[^clangdefer]: The Clang Team, *Clang command line argument reference*, `-fdefer-ts`. https://clang.llvm.org/docs/ClangCommandLineReference.html (accessed 2026-12-11).
[^assert]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §7.2 Diagnostics, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^c23]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, Annex M.2 Fifth Edition, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^malloc3]: The Linux man-pages project, *malloc(3)*, Linux manual page, NOTES. https://man7.org/linux/man-pages/man3/malloc.3.html (accessed 2026-12-11).
