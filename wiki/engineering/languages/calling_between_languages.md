---
title: Calling Between Languages
summary: "How code in one language calls another: the C ABI as common ground, cgo, ctypes, Rust's extern blocks, JNI and the Java FFM API, P/Invoke, and WebAssembly, with the ownership and string traps at every boundary."
sensitivity: public
skills:
  - ../../../skills/engineering/languages/port_code_between_languages/SKILL.md
  - ../../../skills/engineering/languages/rust_project/SKILL.md
external: []
last_verified: 2026-12-11
---

# Calling Between Languages

> **In short:** Almost every language can call, and be called through, the C calling convention, so C's ABI is the common ground. The call itself is the easy part. The hard parts are what the arguments mean: who owns the memory a pointer points at, how a string is represented, and what happens to errors that try to cross. WebAssembly is a different answer: a portable binary format with a deliberately small interface.

A foreign function interface (FFI) lets one language call functions written in another. The Rust book defines it as a way for a programming language to define functions and enable a different (foreign) language to call those functions.[^rustffi] The calling language has to know the other side's *application binary interface* (ABI): where arguments go, how results come back. The Rust book calls the `"C"` ABI the most common and says it follows the C programming language's ABI.[^rustffi]

## What crosses a boundary safely

Plain numbers (integers, floats), pointers, and structs laid out the way C lays them out. Anything richer (a Go slice, a Python object, a Rust `String`, an exception) has no C representation and has to be converted at the boundary. Layout rules are in [Structs, Alignment and ABI](c/structs_alignment_and_abi.md).

## Python calling C: ctypes

The `ctypes` module is, in its own title, a foreign function library for Python.[^ctypes] It loads a shared library and calls its functions without a compiler. Two settings matter: by default functions are assumed to return the C `int` type, so a function returning anything else needs its `restype` set, and `argtypes` tells ctypes how to convert the arguments.[^ctypes]

<!-- check: run -->
```python
import ctypes

libc = ctypes.CDLL(None)
libc.strlen.argtypes = [ctypes.c_char_p]
libc.strlen.restype = ctypes.c_size_t
print(libc.strlen(b"hello"))
```

<!-- check: output -->
```text
5
```

A function that returns a pointer or a 64-bit value therefore needs its `restype` set explicitly. `ctypes` is convenient for a handful of functions; for a large API a generated binding or a compiled extension is usually less error-prone. See [Python Files, Subprocesses and Text](python/files_subprocesses_and_text.md) for the simpler alternative of running a program.

## Go calling C: cgo

A Go file that imports the pseudo-package `"C"` can include C code in the comment just above the import and call into it.[^cgo] Strings must be converted: `C.CString` allocates C memory, and the caller is responsible for freeing it, for instance with `C.free`.[^cgo]

<!-- check: run -->
```go
package main

/*
#include <stdlib.h>
#include <string.h>

static size_t twice_len(const char *s) { return 2 * strlen(s); }
*/
import "C"

import (
	"fmt"
	"unsafe"
)

func main() {
	cs := C.CString("hello")
	defer C.free(unsafe.Pointer(cs))
	fmt.Println(C.twice_len(cs))
}
```

<!-- check: output -->
```text
10
```

Two costs matter. First, the pointer rules: Go code may pass a Go pointer to C only if the memory it points to does not contain Go pointers to memory that is unpinned, and a check for violations runs at run time.[^cgo] Second, the build: cgo needs a C compiler on the path, and it is disabled by default when cross-compiling.[^cgo] A project that ships binaries for many targets often prefers pure-Go dependencies for that reason. See [Building Go Binaries](go/building_binaries.md).

## Rust calling C, and being called

Rust declares foreign functions in an `unsafe extern "C"` block. Items in it are implicitly unsafe, because the other language does not enforce Rust's rules, but one can be marked `safe` when it has no memory-safety conditions.[^rustffi]

<!-- check: run -->
```rust
unsafe extern "C" {
    safe fn abs(input: i32) -> i32;
}

fn main() {
    println!("{}", abs(-3));
}
```

<!-- check: output -->
```text
3
```

To export a function to C, it needs the C ABI and an unmangled name. In the 2024 edition the attribute is written `#[unsafe(no_mangle)]`.[^abi] A crate built with `--crate-type=cdylib` produces a dynamic system library meant to be loaded from another language.[^link] See [Rust](rust.md).

## Java and C#

- **Java:** JNI is the old route. JEP 454, delivered in JDK 22, adds the Foreign Function and Memory API with the stated goal of replacing the brittle machinery of native methods and JNI with a pure-Java API.[^jep454]
- **C#:** P/Invoke gives managed code access to structs, callbacks and functions in unmanaged libraries; current code declares them with the `LibraryImport` attribute.[^pinvoke]

## WebAssembly

WebAssembly (Wasm) is a binary instruction format for a stack-based virtual machine, designed as a portable compilation target for programming languages.[^wasm] The core specification provides only four basic number types and a linear memory, a contiguous mutable array of raw bytes, with a trap if an access is out of bounds.[^wasmspec] So a call between a Wasm module and its host passes numbers, and anything bigger (a string, a struct) is passed as an offset and length into linear memory. Tooling hides this; knowing it explains why strings are the expensive part. WASI is a group of standards-track API specifications for software compiled to Wasm, giving a standard system interface.[^wasi]

## Traps at every boundary

- **Ownership.** Whoever allocates must say who frees, and use the matching free. Memory from `malloc` is not freed by a Go or Rust allocator. See [Memory Management Compared](memory_management_compared.md).
- **Strings.** C strings end with a zero byte, and many languages' strings do not and may hold zero bytes. Encoding assumptions (UTF-8 or not) must match. See [Unicode and Text](../data/unicode_and_text.md).
- **Errors.** C has no exceptions. Convert failures to return codes at the edge. See [Error Handling Compared](error_handling_compared.md).
- **Threads and callbacks.** A callback from C into a runtime with its own scheduler or collector has rules of its own; read the FFI's documentation before using one.
- **Cost.** Each crossing has overhead, so make fewer, larger calls rather than many tiny ones. Measure; do not assume.

## References

[^rustffi]: Steve Klabnik and Carol Nichols, *The Rust Programming Language*, chapter 20.1, Unsafe Rust, Using extern Functions to Call External Code. https://doc.rust-lang.org/book/ch20-01-unsafe-rust.html (accessed 2026-12-11).
[^ctypes]: Python Software Foundation, *ctypes: A foreign function library for Python*, Python 3.15 documentation. https://docs.python.org/3/library/ctypes.html (accessed 2026-12-11).
[^cgo]: The Go Authors, *Command cgo*. https://pkg.go.dev/cmd/cgo (accessed 2026-12-11).
[^abi]: The Rust Project, *The Rust Reference*, Application binary interface attributes. https://doc.rust-lang.org/reference/abi.html (accessed 2026-12-11).
[^link]: The Rust Project, *The Rust Reference*, Linkage. https://doc.rust-lang.org/reference/linkage.html (accessed 2026-12-11).
[^jep454]: Maurizio Cimadamore, *JEP 454: Foreign Function & Memory API*, OpenJDK. https://openjdk.org/jeps/454 (accessed 2026-12-11).
[^pinvoke]: Microsoft, *Platform Invoke (P/Invoke)*, .NET documentation. https://learn.microsoft.com/en-us/dotnet/standard/native-interop/pinvoke (accessed 2026-12-11).
[^wasm]: WebAssembly project, *WebAssembly*. https://webassembly.org/ (accessed 2026-12-11).
[^wasmspec]: WebAssembly Community Group, *WebAssembly Specification, Overview*. https://webassembly.github.io/spec/core/intro/overview.html (accessed 2026-12-11).
[^wasi]: Bytecode Alliance, *WASI*. https://wasi.dev/ (accessed 2026-12-11).
