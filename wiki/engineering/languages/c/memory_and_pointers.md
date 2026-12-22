---
title: Memory and Pointers in C
summary: Storage durations and lifetimes, the stack and the heap, who owns an allocation, and why an array is not a pointer even though it usually turns into one.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/c/memory_safety_review/SKILL.md
  - ../../../../skills/engineering/languages/c/project_conventions/SKILL.md
external: []
last_verified: 2026-12-11
---

# Memory and Pointers in C

> **In short:** every object in C has a lifetime fixed by its storage duration. A pointer is only usable while the object it points to is alive. Heap memory lives until someone frees it, so every allocation needs exactly one owner who will. Arrays turn into pointers to their first element in most expressions, and lose their size when they do.

C gives you addresses and trusts you with them. Nothing at run time checks that a pointer still points at something alive, or that an index is inside an array. The rules below are what you have to keep in your head instead.

## Storage durations

The standard names four storage durations, which decide an object's lifetime: static, thread, automatic and allocated.[^storage]

| Duration | Declared as | Lives |
|---|---|---|
| Static | file scope, or `static` inside a function | The whole run; initialised once, before start-up |
| Thread | `thread_local` | The whole life of its thread; one copy per thread |
| Automatic | ordinary local variables | From entry to its block until the block ends |
| Allocated | `malloc`, `calloc`, `realloc`, `aligned_alloc` | Until `free` |

The key sentence is in §6.2.4: if an object "is referred to outside of its lifetime, the behavior is undefined", and a pointer to it becomes indeterminate when the object's lifetime ends.[^storage] Returning the address of a local variable is the textbook case: the pointer survives, the object doesn't. Compilers catch the simplest form: Clang warns with `-Wreturn-stack-address` and GCC with `-Wreturn-local-addr`, both on by default.

The automatic variables of a function usually live on the call stack, which is small and fixed in size. On systems with POSIX's XSI option, `ulimit -s` reports or sets that limit, in units of 1024 bytes.[^ulimit] Large arrays belong on the heap.

## The heap and ownership

`malloc` returns a pointer to space for an object, or a null pointer if it cannot allocate.[^memmgmt] A few details trip people up:

- `free(NULL)` does nothing, by definition, so cleanup code can free unconditionally.[^memmgmt]
- Asking for zero bytes is implementation-defined: you may get a null pointer or a unique pointer you mustn't use.[^memmgmt]
- `realloc` with a size of zero is **undefined behaviour** in C23.[^realloc] Call `free` instead.
- If `realloc` fails it returns a null pointer and "the old object is not deallocated".[^realloc] Writing `p = realloc(p, n)` therefore leaks the old block on failure. Assign to a temporary first.
- On Linux, a non-null result from `malloc` doesn't guarantee the memory is there: the kernel overcommits by default, and if memory runs out later a process can be killed by the OOM killer.[^malloc3]

C has no owner type, so ownership is a convention you write down. For each pointer, someone must be able to say who frees it. Common rules that keep this manageable:

1. **The allocator frees.** A module that allocates something provides the function that frees it (`thing_new` and `thing_free`).
2. **Borrowed pointers are marked `const`** where they are only read, and are never kept after the call returns unless the documentation says so.
3. **Transfers are named.** A function that takes ownership says so in its name or its comment.
4. **After `free`, the pointer is dead.** Setting it to null helps only for that one variable; copies elsewhere still point at freed memory.

## A growable array, done carefully

This is the pattern most C programs need sooner or later. It checks the size calculation for overflow with C23's `ckd_mul` (see [Integers and Conversions](integers_and_conversions.md)), keeps the old pointer until `realloc` succeeds, and has one owner that frees at the end.

<!-- check: run -->
```c
#include <stdckdint.h>
#include <stdio.h>
#include <stdlib.h>

typedef struct {
    int *items;
    size_t len, cap;
} IntVec;

/* Append one value, growing the buffer when it is full. Returns false on failure. */
static bool vec_push(IntVec *v, int value) {
    if (v->len == v->cap) {
        size_t new_cap = v->cap ? v->cap * 2 : 4;
        size_t bytes;
        if (ckd_mul(&bytes, new_cap, sizeof *v->items))
            return false;                       /* size would overflow */
        int *grown = realloc(v->items, bytes);  /* keep the old pointer until this succeeds */
        if (grown == nullptr)
            return false;
        v->items = grown;
        v->cap = new_cap;
    }
    v->items[v->len++] = value;
    return true;
}

int main(void) {
    IntVec v = {0};
    for (int i = 0; i < 100; i++) {
        if (!vec_push(&v, i)) {
            free(v.items);
            return EXIT_FAILURE;
        }
    }
    printf("len=%zu cap=%zu last=%d\n", v.len, v.cap, v.items[v.len - 1]);
    free(v.items);    /* one owner, one free */
    return EXIT_SUCCESS;
}
```

<!-- check: output -->
```text
len=100 cap=128 last=99
```

Using memory after freeing it is undefined behaviour, and usually it seems to work, which is what makes it dangerous. AddressSanitizer catches it at run time; here the program stops with a `heap-use-after-free` report:

<!-- check: fails -->
```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(void) {
    char *name = malloc(16);
    if (name == nullptr) return EXIT_FAILURE;
    strcpy(name, "draft");
    free(name);
    printf("%s\n", name);   /* use after free */
}
```

GCC can also catch this one without running it: `-Wuse-after-free=2`, part of `-Wall`, warns about uses of a pointer after `free` or `realloc`.[^uaf] Both tools are described in [Warnings, Sanitizers and Static Analysis](warnings_sanitizers_and_static_analysis.md).

## Arrays are not pointers

An array is a block of elements; `sizeof` gives the size of the whole block. But in almost every expression an array is converted to a pointer to its first element; the exceptions are `sizeof`, the `typeof` operators, unary `&`, and a string literal initialising an array.[^decay] A function parameter declared as an array is really a pointer, so `sizeof` inside the function gives the size of a pointer. Clang flags it:

<!-- check: fails -->
```c
#include <stddef.h>

size_t count_in(const int arr[]) { return sizeof arr; }   /* size of a pointer, not the array */
```

The consequence is that a C function cannot learn an array's length from the array. Pass the length beside it, as `(const int *items, size_t n)`, or keep both in a struct as `IntVec` does. Getting this wrong is the root of most buffer overflows ([Strings and Buffers](strings_and_buffers.md)).

## Pointer arithmetic

Adding to a pointer moves in units of the element type. The result must stay within the same array, or point one past its last element; anything else is undefined, as is dereferencing the one-past-the-end pointer.[^additive] Subtracting two pointers is only defined when both point into the same array. These rules are why a bounds check is written against the length, `i < n`, before the pointer is formed, not afterwards.

## Variable length arrays

`int buf[n]` with a run-time `n` is a variable length array. Its lifetime runs from its declaration to the end of its scope, and C23 lets an implementation leave out VLAs with automatic storage, signalled by `__STDC_NO_VLA__`.[^vla] A VLA sized from untrusted input can exhaust the stack with no way to detect failure, unlike `malloc`, which returns null. GCC's and Clang's `-Wvla` warn on every use.

## References

[^storage]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §6.2.4 Storage durations of objects, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^memmgmt]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §7.24.3 Memory management functions and §7.24.3.3 The free function, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^realloc]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §7.24.3.7 The realloc function, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^malloc3]: The Linux man-pages project, *malloc(3)*, Linux manual page, NOTES. https://man7.org/linux/man-pages/man3/malloc.3.html (accessed 2026-12-11).
[^ulimit]: The Open Group, *ulimit*, POSIX.1-2024 (IEEE Std 1003.1-2024). https://pubs.opengroup.org/onlinepubs/9799919799/utilities/ulimit.html (accessed 2026-12-11).
[^uaf]: Free Software Foundation, *Using the GNU Compiler Collection*, Options to Request or Suppress Warnings, `-Wuse-after-free`. https://gcc.gnu.org/onlinedocs/gcc/Warning-Options.html (accessed 2026-12-11).
[^decay]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §6.3.2.1 Lvalues, arrays, and function designators, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^additive]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §6.5.7 Additive operators, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^vla]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §6.2.4 Storage durations of objects and §6.10.10.4 Conditional feature macros, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
