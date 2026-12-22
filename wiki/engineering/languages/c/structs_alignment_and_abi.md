---
title: Structs, Alignment and ABI in C
summary: How C lays out structs in memory (alignment, padding, flexible array members, bit-fields), why that layout must never be written straight to a file or socket, and what a stable library ABI requires.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/c/library_api/SKILL.md
external: []
last_verified: 2026-12-11
---

# Structs, Alignment and ABI in C

> **In short:** a struct's members sit in declaration order, with padding inserted so each one is suitably aligned; the platform's ABI decides the details. That makes a struct's bytes a private, platform-specific format. To exchange data with files or other machines, encode each field explicitly. To keep a shared library compatible, don't expose struct layouts in its public header.

## Layout: order, alignment, padding

The standard fixes a few things and leaves the rest to the implementation. Members are laid out in the order they are declared, a pointer to the struct points to its first member, and "[t]here may be unnamed padding within a structure object, but not at its beginning".[^struct] The exact alignment of each member is implementation-defined.[^impl]

The rest is the platform ABI. Arm's procedure-call standard for 64-bit, for example, says an aggregate's alignment is that of its most-aligned member, and its size is "the smallest multiple of its alignment that is sufficient to hold all of its members".[^aapcs] Other 64-bit ABIs follow the same idea. The result is that member order changes a struct's size: put a `char` before an `int64_t` and seven bytes of padding follow it.

`offsetof(type, member)` from `<stddef.h>` gives a member's byte offset as a constant,[^offsetof] and GCC's `-Wpadded` warns whenever padding is added, which is useful for checking a hot struct but too noisy to leave on.[^wpadded]

The program below shows the cost of member order, a flexible array member, and byte-order-independent encoding. Sizes are from arm64 macOS; on other LP64 platforms they are typically the same.

<!-- check: run -->
```c
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

struct loose { char tag; int64_t id; char flag; };   /* padding after tag and flag */
struct tight { int64_t id; char tag; char flag; };   /* same fields, largest first */

/* Header plus a variable number of bytes in one allocation. */
struct message {
    uint32_t len;
    unsigned char data[];   /* flexible array member */
};

/* Encode a 32-bit value as 4 big-endian bytes, whatever the host's byte order. */
static void put_be32(unsigned char out[4], uint32_t v) {
    out[0] = (unsigned char)(v >> 24);
    out[1] = (unsigned char)(v >> 16);
    out[2] = (unsigned char)(v >> 8);
    out[3] = (unsigned char)v;
}

static uint32_t get_be32(const unsigned char in[4]) {
    return (uint32_t)in[0] << 24 | (uint32_t)in[1] << 16 | (uint32_t)in[2] << 8 | in[3];
}

int main(void) {
    printf("loose: size %zu, id at %zu, flag at %zu\n",
           sizeof(struct loose), offsetof(struct loose, id), offsetof(struct loose, flag));
    printf("tight: size %zu\n", sizeof(struct tight));

    const char *text = "ping";
    struct message *m = malloc(sizeof *m + strlen(text));
    if (m == nullptr) return EXIT_FAILURE;
    m->len = (uint32_t)strlen(text);
    memcpy(m->data, text, m->len);
    printf("message: %u bytes, header %zu\n", m->len, sizeof *m);
    free(m);

    unsigned char wire[4];
    put_be32(wire, 0x0A0B0C0D);
    printf("wire: %02X %02X %02X %02X -> 0x%08X\n", wire[0], wire[1], wire[2], wire[3], get_be32(wire));
}
```

<!-- check: output -->
```text
loose: size 24, id at 8, flag at 16
tight: size 16
message: 4 bytes, header 4
wire: 0A 0B 0C 0D -> 0x0A0B0C0D
```

## Flexible array members

The last member of a struct may be an array with no size, `unsigned char data[];`. The struct's size is computed as if that member weren't there (plus possibly some trailing padding), and you allocate `sizeof *m + n` to get room for `n` elements in the same block.[^struct] It replaces the older tricks of declaring `data[1]`, or `data[0]` as a GNU extension; GCC's manual calls the C99 flexible array member the preferred mechanism.[^zerolen]

## Bit-fields

Bit-fields (`unsigned ready : 1;`) save space, but almost everything about their placement is implementation-defined: whether one may straddle a storage unit, and whether units fill from the high-order or low-order end.[^bitfield] They are fine for flags inside one program and wrong for matching an external format such as a protocol header or a hardware register map shared with other compilers. Use masks and shifts on a fixed-width integer for those.

## Padding has no defined value

When a struct is stored, its padding bytes "take unspecified values".[^padding] Two consequences:

- **Don't compare structs with `memcmp`.** Two structs with equal members may differ in their padding. Compare member by member.
- **Don't copy a struct's bytes to a less trusted place** (a file, a socket, user space in a kernel) without clearing it first: padding can hold leftover data from the stack. C23's empty initializer `= {}` initialises every member to zero and "any padding" to zero bits,[^init] and `memset` to zero before filling the fields works in any version.

## Bytes on the wire

Writing a struct with `fwrite(&s, sizeof s, 1, f)` produces a file that depends on the compiler's padding, the platform's integer sizes, and its byte order. C23 names the two common byte orders and adds `__STDC_ENDIAN_NATIVE__` to `<stdbit.h>` to report the host's.[^endian] But the portable approach needs no query at all: encode each field with shifts into an `unsigned char` array in the order the format specifies, as `put_be32` and `get_be32` do above. That code is correct on any host, has no alignment or aliasing problems, and compilers generally recognise the pattern.

`<stdbit.h>` comes with the C library rather than the compiler; the macOS SDK on the machine behind this page did not yet provide it, for either Apple Clang 21 or GCC 16.

`#pragma pack` and `__attribute__((packed))` remove padding, but they make members unaligned. GCC warns by default when you take the address of a packed member, because the result "usually results in an unaligned pointer value";[^packed] dereferencing such a pointer can be slow or fault, depending on the processor. Packing is for matching a layout someone else defined, not for serialisation.

## Library ABI

A shared library's ABI is everything a compiled program depends on: function names and signatures, the size and layout of every struct the program sees, enum values, and calling conventions. Changing any of them without changing the library's soname ([Compilation and Linking](compilation_and_linking.md)) breaks programs that were compiled against the old version, silently.

The usual defence is an **opaque type**. The public header declares only `typedef struct parser parser;` and functions that take `parser *`; the struct's definition lives in a `.c` file. Callers can't allocate one or read its fields, so its layout can change freely between releases. The cost is a heap allocation per object and a function call per field access.

Other rules that keep an ABI stable:

- Add new functions instead of changing existing signatures.
- Only *append* enum values, and never renumber.
- If a public struct is unavoidable (an options struct, say), put a size or version field first so the library can tell which layout the caller compiled against.
- Export only the public API: build with `-fvisibility=hidden` and mark public functions explicitly.

C23 adds one ABI-relevant feature: an enum can name a fixed underlying type, `enum color : uint8_t { RED, GREEN };`, which then decides its size and alignment within structs.[^c23]

## References

[^struct]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §6.7.3.2 Structure and union specifiers, paragraphs 17 to 20, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^impl]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, Annex J.3.10 Structures, unions, enumerations, and bit-fields, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^aapcs]: Arm Limited, *Procedure Call Standard for the Arm 64-bit Architecture (AArch64)*, release 2026Q3, Aggregates. https://raw.githubusercontent.com/ARM-software/abi-aa/main/aapcs64/aapcs64.rst (accessed 2026-12-11).
[^offsetof]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §7.21 Common definitions <stddef.h>, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^wpadded]: Free Software Foundation, *Using the GNU Compiler Collection*, Options to Request or Suppress Warnings, `-Wpadded`. https://gcc.gnu.org/onlinedocs/gcc/Warning-Options.html (accessed 2026-12-11).
[^zerolen]: Free Software Foundation, *Using the GNU Compiler Collection*, Arrays of Length Zero. https://gcc.gnu.org/onlinedocs/gcc/Zero-Length.html (accessed 2026-12-11).
[^bitfield]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §6.7.3.2 Structure and union specifiers, paragraph 13, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^padding]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §6.2.6.1 General, paragraph 6, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^init]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §6.7.11 Initialization, paragraph 11, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^endian]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, §7.18.2 Endian, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
[^packed]: Free Software Foundation, *Using the GNU Compiler Collection*, Options to Request or Suppress Warnings, `-Wno-address-of-packed-member`. https://gcc.gnu.org/onlinedocs/gcc/Warning-Options.html (accessed 2026-12-11).
[^c23]: ISO/IEC JTC1/SC22/WG14, *N3220: ISO/IEC 9899:2024 working draft*, Annex M.2 Fifth Edition, 2024. https://www.open-std.org/jtc1/sc22/wg14/www/docs/n3220.pdf (accessed 2026-12-11).
