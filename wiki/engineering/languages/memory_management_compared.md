---
title: Memory Management Compared
summary: "Manual, ownership-based, reference-counted and tracing-collected memory: how each works, what it costs, and which languages use which."
sensitivity: public
skills:
  - ../../../skills/engineering/languages/learn_new_language/SKILL.md
  - ../../../skills/engineering/languages/port_code_between_languages/SKILL.md
external: []
last_verified: 2026-12-11
---

# Memory Management Compared

> **In short:** Every language answers one question: who frees this memory, and when? The answers fall into four families. The programmer frees it (C, Zig), the compiler works out the moment from ownership rules (Rust, and C++ with RAII), a counter frees it when the last user lets go (Python, Swift), or a collector finds the unused memory later (Go, Java, C#, Kotlin, Ruby, Lua). Real languages mix them.

A program asks for memory, uses it, and must hand it back. Hand it back too early and the program reads memory that now belongs to something else. Too late, or never, and the program grows until it is killed. The four families differ in who carries that duty, and in what the program pays for the answer.

## The four families

| Family | Who frees, and when | Typical failures | Languages |
|---|---|---|---|
| Manual | The programmer, with an explicit call | Use after free, double free, leaks | C, Zig |
| Scope and ownership | The compiler inserts the release when the owner goes away | Fights with the compiler (Rust); mistakes in raw pointers (C++) | Rust, C++ |
| Reference counting | A counter reaching zero | Cycles that never reach zero; counter cost on every copy | Python, Swift, PHP |
| Tracing collection | A collector periodically finds what is unreachable | Pauses, memory held longer than needed, tuning | Go, Java, Kotlin, C#, Ruby, Lua |

## Manual: C and Zig

In C the program calls `malloc` and `free` and nothing checks it. The details, and the tools that catch mistakes, are in [Memory and Pointers](c/memory_and_pointers.md) and [Warnings, Sanitizers and Static Analysis](c/warnings_sanitizers_and_static_analysis.md).

Zig is also manual but changes where the allocator lives. The language reference says Zig performs no memory management on behalf of the programmer, and that programmers must always be able to answer *where are the bytes?*. C has a default allocator; by convention Zig has none, and a function that needs to allocate takes an `Allocator` parameter.[^zigmem] The overview adds that Zig has "no hidden memory allocations".[^zigov] The caller can therefore see, and choose, every allocation. See [Zig](zig.md).

## Ownership: Rust and RAII

Rust gives every value one owner. The Rust book states three rules: each value has an owner, there can be only one owner at a time, and when the owner goes out of scope the value is dropped.[^own] There is no collector and no counter: the compiler knows at compile time where each value dies.

References borrow without owning. The book's rule is that at any given time you can have either one mutable reference or any number of immutable references, which is how Rust prevents data races at compile time.[^borrow]

C++ reaches a similar place by convention instead of enforcement. The C++ Core Guidelines' first resource rule is to manage resources automatically using resource handles and RAII (resource acquisition is initialization).[^raii] A `std::unique_ptr` or `std::vector` frees its contents in its destructor. Nothing stops code from also using raw `new` and `delete`; that is the difference from Rust. See [Rust](rust.md) and [C++](cpp.md).

A move makes the old name unusable. This program does not compile, and that is the point:

<!-- check: fails -->
```rust
fn main() {
    let a = String::from("hello");
    let b = a;
    println!("{a} {b}");
}
```

Drop order is deterministic, so resources other than memory (files, locks) are released at the same moment:

<!-- check: run -->
```rust
struct Noisy(&'static str);

impl Drop for Noisy {
    fn drop(&mut self) {
        println!("drop {}", self.0);
    }
}

fn main() {
    let _a = Noisy("a");
    {
        let _b = Noisy("b");
        println!("inner scope ends");
    }
    println!("main ends");
}
```

<!-- check: output -->
```text
inner scope ends
drop b
main ends
drop a
```

## Reference counting: Python and Swift

Each object carries a count of its users and is freed when the count hits zero. Freeing is prompt and predictable, which suits resources like files.

The weakness is the cycle: two objects that point at each other never reach zero. Python keeps reference counting and adds a cycle collector. Its `gc` module documentation says the collector supplements the reference counting already used in Python.[^pygc] Swift counts references only for class instances, not for structures and enumerations, which are value types.[^arc] A strong reference cycle between class instances has to be broken by the programmer with weak or unowned references.[^arc]

<!-- check: run -->
```python
import gc
import weakref


class Node:
    pass


a, b = Node(), Node()
a.other, b.other = b, a
probe = weakref.ref(a)
del a, b
gc.disable()
print("alive after del:", probe() is not None)
gc.collect()
print("alive after collect:", probe() is not None)
```

<!-- check: output -->
```text
alive after del: True
alive after collect: False
```

## Tracing collectors: Go, Java and others

A collector finds what the program can still reach and reclaims the rest, so the program never frees anything. The cost moves to the collector's work and its tuning.

Go's collector does most of its work concurrently with the program, to reduce latency, and the Go guide says collecting concurrently often leads to lower throughput than an equivalent stop-the-world collector. Its main tuning settings are `GOGC` and `GOMEMLIMIT`.[^gogc] Values the compiler can prove do not outlive their function live on the goroutine stack and never reach the collector.[^gogc]

The JVM ships several collectors. Oracle's tuning guide describes serial, parallel, G1 and ZGC, says G1 is selected by default on most hardware and operating system configurations, and describes ZGC as trading some throughput for pause times under a millisecond.[^jvmgc] The same guide advises letting the VM choose a collector first and tuning only if the result misses the goals.[^jvmgc] See [Java and the JVM](java_and_the_jvm.md).

Lua describes itself as having automatic memory management with incremental garbage collection.[^lua] Ruby's `GC` module is a mark-and-sweep collector.[^rubygc]

## Choosing between them

These are judgements, not rules.

- **Pause-sensitive or very small targets** (kernels, firmware, tight audio loops) point to manual or ownership-based memory, because they have no collector to schedule.
- **Services where developer time matters more than the last bit of memory** are well served by a collector; Go's `GOMEMLIMIT` and the JVM's collector choice are the main levers when it misbehaves.
- **Resources that are not memory** (sockets, file handles, locks) are not what a tracing collector is for. Scope-based release (Rust and C++ destructors, Python `with`, Go `defer`) is the usual answer in every family.
- **Memory safety** is mostly a property of the family: collectors and ownership rule out use after free in safe code, manual management does not. See [Memory Safety and Languages](../secure_coding/memory_safety_and_languages.md).

## Traps that cross languages

- A collector does not fix *logical* leaks: a map that only grows keeps everything in it reachable.
- Reference counting plus callbacks plus closures makes accidental cycles easy.
- Crossing a language boundary changes who owns the memory. See [Calling Between Languages](calling_between_languages.md).

## References

[^zigmem]: Zig Software Foundation, *Zig Language Reference 0.17.1*, section Memory. https://ziglang.org/documentation/0.17.1/ (accessed 2026-12-11).
[^zigov]: Zig Software Foundation, *Overview*, Feature Highlights. https://ziglang.org/learn/overview/ (accessed 2026-12-11).
[^own]: Steve Klabnik and Carol Nichols, *The Rust Programming Language*, chapter 4.1, What Is Ownership? https://doc.rust-lang.org/book/ch04-01-what-is-ownership.html (accessed 2026-12-11).
[^borrow]: Steve Klabnik and Carol Nichols, *The Rust Programming Language*, chapter 4.2, References and Borrowing. https://doc.rust-lang.org/book/ch04-02-references-and-borrowing.html (accessed 2026-12-11).
[^raii]: Bjarne Stroustrup and Herb Sutter (eds.), *C++ Core Guidelines*, rule R.1. https://isocpp.github.io/CppCoreGuidelines/CppCoreGuidelines (accessed 2026-12-11).
[^pygc]: Python Software Foundation, *gc: Garbage Collector interface*, Python 3.15 documentation. https://docs.python.org/3/library/gc.html (accessed 2026-12-11).
[^arc]: Apple Inc. and the Swift project, *The Swift Programming Language*, Automatic Reference Counting. https://raw.githubusercontent.com/swiftlang/swift-book/main/TSPL.docc/LanguageGuide/AutomaticReferenceCounting.md (accessed 2026-12-11).
[^gogc]: The Go Authors, *A Guide to the Go Garbage Collector*. https://go.dev/doc/gc-guide (accessed 2026-12-11).
[^jvmgc]: Oracle, *Java Platform, Standard Edition HotSpot Virtual Machine Garbage Collection Tuning Guide*, Available Collectors (JDK 25). https://docs.oracle.com/en/java/javase/25/gctuning/available-collectors.html (accessed 2026-12-11).
[^lua]: PUC-Rio, *About Lua*. https://www.lua.org/about.html (accessed 2026-12-11).
[^rubygc]: Ruby core team, *GC*, Ruby documentation. https://docs.ruby-lang.org/en/master/GC.html (accessed 2026-12-11).
