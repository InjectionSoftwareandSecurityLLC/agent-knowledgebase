---
title: Zig
summary: "What Zig is, why it passes allocators explicitly, how its error unions and comptime work, and the caveat that it is still below version 1.0."
sensitivity: public
skills:
  - ../../../skills/engineering/languages/learn_new_language/SKILL.md
external: []
last_verified: 2026-12-11
---

# Zig

> **In short:** Zig is a small systems language in the same niche as C. It has no garbage collector, no hidden allocation and no hidden control flow; allocation is explicit because functions that need memory take an allocator as an argument. Its errors are values in a union type. The latest stable release is 0.17.1, so the language is still below 1.0 and its details change between releases.[^dl]

The Zig project describes it as a general-purpose programming language and toolchain for maintaining robust, optimal and reusable software.[^home] Its overview says the whole syntax is specified by a 580-line PEG grammar, and that there is no hidden control flow, no hidden memory allocations, no preprocessor, and no macros: if code doesn't look like it is jumping away to call a function, then it isn't.[^overview] This is a deliberate contrast with C++ (operator overloading, hidden constructors and destructors) and with C (the preprocessor).

## Memory

The language reference says Zig performs no memory management on behalf of the programmer, which is why it has no runtime. The question a Zig programmer must always be able to answer is *where are the bytes?*. C has a default allocator (`malloc`, `realloc`, `free`); by convention Zig has none, and functions that need to allocate accept an `Allocator` parameter.[^ref] Callers choose the strategy: an arena that frees everything at once, a fixed buffer, or a general-purpose allocator.

The standard testing allocator turns leaks into test failures: the default test runner reports any leaks found from using `std.testing.allocator`.[^ref] See [Memory Management Compared](memory_management_compared.md).

## Errors

An error set is like an enum. An error union is created with the `!` operator, so a function returning `!u32` returns either a `u32` or an error.[^ref] The caller must handle the union, usually with `try`, which returns the error to the caller, or `catch`. `errdefer` runs a cleanup expression only when the function leaves with an error.[^ref] See [Error Handling Compared](error_handling_compared.md).

## comptime and C

Types are values that must be known at compile time, so `comptime` parameters take the place of macros and templates: a generic data structure is simply a function that returns a type.[^overview] The overview also says Zig is a C compiler, and shows `@cImport` importing C types, functions and simple macros directly into Zig without separate bindings.[^overview] That makes it practical to adopt the language gradually next to a C code base. See [Calling Between Languages](calling_between_languages.md).

<!-- check: skip: no toolchain here -->
```zig
const std = @import("std");

fn parse(text: []const u8) !u32 {
    return std.fmt.parseInt(u32, text, 10);
}

pub fn main() void {
    const n = parse("42") catch |err| {
        std.debug.print("error: {}\n", .{err});
        return;
    };
    std.debug.print("n = {}\n", .{n});
}
```

## Toolchain

`zig build-exe file.zig` compiles one file, `zig test` runs its tests, and `zig build` drives a project from its `build.zig`.[^ref] Because the language is below 1.0, pin the exact Zig version in the project and expect to update code when moving to a new release.

## When to choose it

Zig suits C-like work where explicit allocation and a simple language are the goal: systems tools, embedded code, and replacing a C build. It is a poor fit where a stable language and a large library ecosystem matter more than control. See [Choosing a Language](choosing_a_language.md); for the language it most resembles, see [C](c/README.md) and [Rust](rust.md).

## References

[^dl]: Zig Software Foundation, *Download*. https://ziglang.org/download/ (accessed 2026-12-11).
[^home]: Zig Software Foundation, *Zig Programming Language*. https://ziglang.org/ (accessed 2026-12-11).
[^overview]: Zig Software Foundation, *Overview*, Feature Highlights. https://ziglang.org/learn/overview/ (accessed 2026-12-11).
[^ref]: Zig Software Foundation, *Zig Language Reference 0.17.1*. https://ziglang.org/documentation/0.17.1/ (accessed 2026-12-11).
