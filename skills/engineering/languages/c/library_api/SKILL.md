---
name: library_api
description: >
  Design the public interface of a C library: its header, naming, error and
  ownership conventions, and how it builds and ships. Use when writing a C
  library others (or other parts of a project) will link against.
sensitivity: public
wiki:
  - ../../../../../wiki/engineering/languages/c/compilation_and_linking.md
  - ../../../../../wiki/engineering/languages/c/structs_alignment_and_abi.md
  - ../../../../../wiki/engineering/languages/c/error_handling_and_cleanup.md
external: []
---

# C Library API

**Use this when:** writing a C library meant to be used behind a stable header, inside a project or for others.

## Rules
- **One public header declares the whole surface.** Everything else is `static` or in private headers. The public header compiles alone and includes what it uses.
- **Prefix every public name** with the library's short name (`foo_open`, `FOO_OK`): C has one global namespace.
- **Pick one error convention and hold it:** a returned status code, or a sentinel plus a documented thread-local error. Say who owns every pointer that crosses the boundary and who frees it.
- **Opaque handles for anything that may change:** expose `typedef struct foo foo;` and functions, not the struct's fields, so layout stays private.
- **Const-qualify input pointers;** take sizes as `size_t`; never take a buffer without its length.
- **A struct in the public ABI is frozen.** Reordering or inserting fields breaks every compiled caller. Add capability through new functions, or a size/version field the caller sets.
- **Guard against C++ callers:** wrap declarations in `extern "C"` under `#ifdef __cplusplus`.

## Steps
1. Draft the header first, as the usage you want; write the implementation to it.
2. Decide the error and ownership model and document it at the top of the header.
3. Build it both ways the project needs (static `.a`, shared `.so`/`.dylib`), and ship the header with it ([makefile](../makefile/SKILL.md)).
4. For a shared library that others depend on, version the soname and keep the ABI stable within a major version.
5. Provide one example program that only includes the public header and links the built library.

## Decisions
- If a field might ever change → make the struct opaque now, not later.
- If callers need to build structs you may extend → give the struct a `size_t size` first field they set.
- If the library handles untrusted input → review it for memory safety ([memory_safety_review](../memory_safety_review/SKILL.md)).
- If unsure → grill the maintainer.
