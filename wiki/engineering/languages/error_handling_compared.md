---
title: Error Handling Compared
summary: "Return codes, error values, result types, checked and unchecked exceptions, and Zig's error unions: how each style makes failure visible and where each one goes wrong."
sensitivity: public
skills:
  - ../../../skills/engineering/languages/learn_new_language/SKILL.md
  - ../../../skills/engineering/languages/port_code_between_languages/SKILL.md
external: []
last_verified: 2026-12-11
---

# Error Handling Compared

> **In short:** Languages differ on one question: can a caller forget that a function might fail? C return codes and unchecked exceptions let the caller forget silently. Go's error values, Rust's `Result`, Swift's `throws` and Zig's error unions put the failure in the function's signature so that forgetting is at least visible. Checked exceptions did the same for Java, with trade-offs that other languages chose not to copy.

All of these styles separate two kinds of failure: the expected (file missing, input invalid, network down) and the programmer's bug (index out of range, impossible state). The first is for the caller to handle. The second usually ends the operation or the process. Where a language draws that line, and how loudly it makes you handle the first kind, is most of the difference.

## The styles

| Style | Failure travels as | Caller can ignore it? | Languages |
|---|---|---|---|
| Return code | A special return value, plus `errno` | Yes, silently | C |
| Error value | A second return value | Yes, but the unused value is visible in the code | Go |
| Result type | A value that is either success or error | Not without unwrapping it | Rust |
| `throws` | A marked path out of the function | Not without `try` or handling | Swift |
| Error union | A union of an error set and the result type | Not without `try` or `catch` | Zig |
| Unchecked exceptions | Stack unwinding to a handler | Yes, silently | Python, Ruby, PHP, C#, Kotlin, C++ |
| Checked exceptions | Stack unwinding, declared in the signature | Compiler forces handling or declaring | Java |

## One failure, three languages

The same operation, parsing a number from text that is not a number:

<!-- check: run -->
```go
package main

import (
	"fmt"
	"strconv"
)

func main() {
	_, err := strconv.Atoi("x")
	fmt.Println(err)
}
```

<!-- check: output -->
```text
strconv.Atoi: parsing "x": invalid syntax
```

<!-- check: run -->
```rust
fn main() {
    let r = "x".parse::<i32>();
    println!("{:?}", r);
    if let Err(e) = r {
        println!("{e}");
    }
}
```

<!-- check: output -->
```text
Err(ParseIntError { kind: InvalidDigit })
invalid digit found in string
```

<!-- check: run -->
```python
try:
    int("x")
except ValueError as e:
    print(type(e).__name__, e)
```

<!-- check: output -->
```text
ValueError invalid literal for int() with base 10: 'x'
```

In Go the error is a value you may drop on the floor with `_`. In Rust the result is an enum, so you cannot get at the number without deciding what to do about the `Err`. In Python nothing in the call tells you it can fail; you must know, or read the docs.

## Return codes: C

A C function returns a status, or a sentinel such as `-1` or `NULL`, and sets `errno`. Nothing forces a check. The cleanup problem (releasing resources on every early exit) is the real cost, and the usual answer is a single exit label. See [Error Handling and Cleanup in C](c/error_handling_and_cleanup.md).

## Error values: Go

A Go function returns `error` as its last result, and the caller decides. Wrapping with `%w`, and checking with `errors.Is` and `errors.AsType`, are covered in [Errors in Go](go/errors.md). Go keeps `panic` for programmer mistakes. The trade-off is repetition: most functions carry `if err != nil` blocks. The Go team has said it should stop trying to solve the syntactic problem for the foreseeable future, so that repetition is likely to stay.[^gosyntax]

## Result types: Rust

Rust groups errors into recoverable and unrecoverable ones. It has no exceptions: recoverable errors use `Result<T, E>`, and the `panic!` macro stops execution on unrecoverable ones.[^rusterr] The `?` operator after a `Result` returns the error to the caller early and otherwise yields the success value.[^rustq] The compiler checks that the function's own return type can carry that error. Libraries usually define an error enum so callers can match on it; applications often collect many error types behind one boxed type. See [Rust](rust.md).

## Exceptions

An exception unwinds the call stack until a handler is found. The code in the middle stays uncluttered, and the cost is that any call may be a hidden exit.

- **Python, Ruby, PHP, C#** use unchecked exceptions. Python's tutorial handles them with `try` and `except` clauses.[^pytry]
- **C++** allows exceptions, and its Core Guidelines tell you to throw an exception to signal that a function can't perform its assigned task (E.2) and to use exceptions for error handling only (E.3).[^cppe] The guidelines also say to develop an error-handling strategy early in a design (E.1).[^cppe] See [C++](cpp.md).
- **Java** splits throwables in two. The Java Language Specification defines unchecked exception classes as the run-time exception classes and the error classes, and checked exception classes as all the rest. The compiler requires a method to catch or declare the checked ones.[^jls] That forces handling, at the price of exception declarations in every signature along a call chain.
- **Kotlin** treats all exceptions as unchecked by default.[^kotlinex]

## Marked throws and error unions

Swift marks a throwing function with `throws` and requires `try` at each call. The language guide lists four ways to handle an error: propagate it, handle it with a `do`-`catch` statement, handle it as an optional value, or assert that it will not occur.[^swifterr]

Zig has error sets, which are like enums, and an error union made with the `!` operator between an error set and a result type.[^ziger] `try` unwraps or returns the error to the caller, and `errdefer` runs cleanup only on the error path.[^ziger] Errors are values, with no hidden control flow. See [Zig](zig.md).

## Choosing and mixing

- **Follow the language's grain.** A Go program that panics for ordinary failures, or a Python program that returns `None` for them, surprises everyone who reads it.
- **Add context where information is available.** The layer that knows the file name should say it. Go wraps, Rust has crates for it, Python can chain exceptions (see the tutorial's section on exception chaining).
- **Decide what crosses a boundary.** C has no exceptions, so failures that cross a C boundary have to become return values on the way out. See [Calling Between Languages](calling_between_languages.md).
- **Keep the bug/failure line clear.** Out-of-range indexes and broken invariants stop the operation; a missing file is a result to handle.
- **Resources are cleaned up by the scope mechanism, not by error handling:** `defer`, destructors, `with`, `finally`, `errdefer`.

## References

[^gosyntax]: Robert Griesemer, *[ On | No ] syntactic support for error handling*, The Go Blog, 2025. https://go.dev/blog/error-syntax (accessed 2026-12-11).
[^rusterr]: Steve Klabnik and Carol Nichols, *The Rust Programming Language*, chapter 9, Error Handling. https://doc.rust-lang.org/book/ch09-00-error-handling.html (accessed 2026-12-11).
[^rustq]: Steve Klabnik and Carol Nichols, *The Rust Programming Language*, chapter 9.2, Recoverable Errors with Result. https://doc.rust-lang.org/book/ch09-02-recoverable-errors-with-result.html (accessed 2026-12-11).
[^pytry]: Python Software Foundation, *Errors and Exceptions*, The Python Tutorial. https://docs.python.org/3/tutorial/errors.html (accessed 2026-12-11).
[^cppe]: Bjarne Stroustrup and Herb Sutter (eds.), *C++ Core Guidelines*, section E, Error handling. https://isocpp.github.io/CppCoreGuidelines/CppCoreGuidelines (accessed 2026-12-11).
[^jls]: Oracle, *The Java Language Specification, Java SE 25 Edition*, chapter 11, Exceptions. https://docs.oracle.com/javase/specs/jls/se25/html/jls-11.html (accessed 2026-12-11).
[^kotlinex]: JetBrains, *Exception and error handling*, Kotlin Documentation. https://kotlinlang.org/docs/exceptions.html (accessed 2026-12-11).
[^swifterr]: Apple Inc. and the Swift project, *The Swift Programming Language*, Error Handling. https://raw.githubusercontent.com/swiftlang/swift-book/main/TSPL.docc/LanguageGuide/ErrorHandling.md (accessed 2026-12-11).
[^ziger]: Zig Software Foundation, *Zig Language Reference 0.17.1*, section Errors. https://ziglang.org/documentation/0.17.1/ (accessed 2026-12-11).
