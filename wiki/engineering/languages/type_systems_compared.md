---
title: Type Systems Compared
summary: "Static and dynamic checking, gradual typing, nominal and structural typing, generics, and null handling, with what each means in practice across the common languages."
sensitivity: public
skills:
  - ../../../skills/engineering/languages/learn_new_language/SKILL.md
  - ../../../skills/engineering/languages/port_code_between_languages/SKILL.md
external: []
last_verified: 2026-12-11
---

# Type Systems Compared

> **In short:** A type system is a set of promises the language checks for you, either before the program runs (static) or while it runs (dynamic). Languages differ on when they check, how types are matched (by name or by shape), how generic code is compiled, and how they treat the absence of a value. Most surprises when moving between languages come from those four choices.

"Strong" and "weak" typing are used loosely and mean different things to different people, so this article avoids them and describes concrete behaviour instead.

## When types are checked

| Approach | What it means | Examples |
|---|---|---|
| Static | The compiler checks types before the program runs | Go, Rust, C, C++, Java, Kotlin, C#, Swift, Zig |
| Dynamic | Types belong to values and are checked as operations run | Python, Ruby, Lua, PHP (by default) |
| Gradual | Optional annotations are checked by a separate tool | Python with a type checker, TypeScript over JavaScript |

Rust's book says plainly that Rust is statically typed and must know the types of all variables at compile time, though the compiler can usually infer them.[^rustty]

Gradual typing is the interesting middle. Python's typing specification describes it as a way to combine static and dynamic typing, letting annotated code opt in to static checking at a fine level of granularity.[^pyspec] The key fact is that the interpreter does not check the annotations: the Python documentation says the runtime does not enforce function and variable type annotations, and that third-party tools such as type checkers use them.[^pytyping]

<!-- check: run -->
```python
def double(n: int) -> int:
    return n * 2


print(double("ab"))
```

<!-- check: output -->
```text
abab
```

A checker such as mypy or pyright would reject that call; Python itself runs it. See [Type Hints](python/type_hints.md). PHP shows both ends: by default it coerces a value of the wrong type into the expected scalar type if it can, and a per-file strict mode (`declare(strict_types=1)`) accepts only exact matches.[^phpstrict]

The same mistake in a static language never produces a binary:

<!-- check: fails -->
```go
package main

func double(n int) int { return n * 2 }

func main() {
	println(double("ab"))
}
```

## Matching types: by name or by shape

- **Nominal.** A type fits a role because it said so. In Rust a type implements a trait through an explicit `impl Trait for Type` block.[^rusttrait] Java classes name the interfaces they implement.
- **Structural.** A type fits if it has the right members. TypeScript's handbook says type compatibility there is based on structural subtyping, relating types solely on their members, in contrast with nominal typing.[^tsstruct] Go sits in between for interfaces: the specification defines a type as implementing an interface when it is an element of the interface's type set, so a method set is enough and there is no `implements` clause.[^gospec]

Structural matching lets a package define the interface it needs without the implementer knowing. Nominal matching makes the relationship explicit and searchable. See [Types, Interfaces and Generics in Go](go/types_interfaces_and_generics.md) and [TypeScript's Type System](typescript/type_system.md).

## Generics: copies or one shared body

Generic code can be compiled once and shared, or copied per type.

- **Rust** monomorphizes: the compiler turns generic code into specific code by filling in the concrete types, so generics do not run slower than concrete types, at the cost of more generated code.[^mono] C++ templates are likewise instantiated per type; see [C++](cpp.md).
- **Java** erases: the Java Language Specification defines type erasure as a mapping from types that may include parameterized types to types that never do.[^erasure] One compiled body serves every instantiation, and the type arguments are mostly gone at run time.

The practical effects of this choice are code size, inlining opportunities and what you can ask about a type at run time. Check each language's own rules before assuming.

## The absence of a value

Null references are the most common runtime type error. Languages answer in four ways.

| Answer | How it works | Languages |
|---|---|---|
| No null at all | An `Option` type that must be unwrapped | Rust (the book notes Rust has no null feature)[^rustnull] |
| Null in the type | `String` and `String?` are different types, checked by the compiler | Kotlin, Swift optionals |
| Null by analysis | Annotations and warnings; runtime behaviour is unchanged | C# nullable reference types |
| Nil is everywhere | Any pointer, map, slice or interface may be nil; you check by habit | Go, Java, C |

Kotlin's documentation names the only possible sources of a `NullPointerException`: an explicit throw, the not-null assertion operator `!!`, some initialization inconsistencies, and Java interoperation.[^ktnull] Swift's guide describes optionals as saying either there is a value or there is not, and ensuring code checks before using it.[^swiftopt] Microsoft's documentation stresses that C#'s nullable annotations produce compiler warnings and leave the runtime behaviour of the program unchanged.[^csnull]

## Traps when moving between languages

- Assuming annotations are enforced (Python).
- Assuming an interface is implemented explicitly, or implicitly, when the target language does the opposite.
- Assuming a generic container of one type is the same at run time as one of another type (erasure versus monomorphization).
- Assuming "nullable" means the same thing: a type in Kotlin, a warning in C#, a habit in Go.

For picking between these on a new project see [Choosing a Language](choosing_a_language.md).

## References

[^rustty]: Steve Klabnik and Carol Nichols, *The Rust Programming Language*, chapter 3.2, Data Types. https://doc.rust-lang.org/book/ch03-02-data-types.html (accessed 2026-12-11).
[^pyspec]: Python typing community, *Type system concepts*, Specification for the Python type system. https://typing.python.org/en/latest/spec/concepts.html (accessed 2026-12-11).
[^pytyping]: Python Software Foundation, *typing: Support for type hints*, Python 3.15 documentation. https://docs.python.org/3/library/typing.html (accessed 2026-12-11).
[^phpstrict]: The PHP Group, *Type declarations*, PHP Manual. https://www.php.net/manual/en/language.types.declarations.php (accessed 2026-12-11).
[^rusttrait]: Steve Klabnik and Carol Nichols, *The Rust Programming Language*, chapter 10.2, Defining Shared Behavior with Traits. https://doc.rust-lang.org/book/ch10-02-traits.html (accessed 2026-12-11).
[^tsstruct]: Microsoft, *Type Compatibility*, TypeScript Handbook. https://www.typescriptlang.org/docs/handbook/type-compatibility.html (accessed 2026-12-11).
[^gospec]: The Go Authors, *The Go Programming Language Specification*, Interface types. https://go.dev/ref/spec (accessed 2026-12-11).
[^mono]: Steve Klabnik and Carol Nichols, *The Rust Programming Language*, chapter 10.1, Generic Data Types. https://doc.rust-lang.org/book/ch10-01-syntax.html (accessed 2026-12-11).
[^erasure]: Oracle, *The Java Language Specification, Java SE 25 Edition*, section 4.6, Type Erasure. https://docs.oracle.com/javase/specs/jls/se25/html/jls-4.html (accessed 2026-12-11).
[^rustnull]: Steve Klabnik and Carol Nichols, *The Rust Programming Language*, chapter 6.1, Defining an Enum. https://doc.rust-lang.org/book/ch06-01-defining-an-enum.html (accessed 2026-12-11).
[^ktnull]: JetBrains, *Null safety*, Kotlin Documentation. https://kotlinlang.org/docs/null-safety.html (accessed 2026-12-11).
[^swiftopt]: Apple Inc. and the Swift project, *The Swift Programming Language*, The Basics. https://raw.githubusercontent.com/swiftlang/swift-book/main/TSPL.docc/LanguageGuide/TheBasics.md (accessed 2026-12-11).
[^csnull]: Microsoft, *Nullable reference types*, C# documentation. https://learn.microsoft.com/en-us/dotnet/csharp/nullable-references (accessed 2026-12-11).
