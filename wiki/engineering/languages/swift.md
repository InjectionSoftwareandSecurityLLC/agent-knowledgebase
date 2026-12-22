---
title: Swift
summary: "What Swift is, how reference counting and value types work, optionals and error handling, and where it runs beyond Apple platforms."
sensitivity: public
skills:
  - ../../../skills/engineering/languages/learn_new_language/SKILL.md
external: []
last_verified: 2026-12-11
---

# Swift

> **In short:** Swift is a compiled, statically typed language developed in the open and used mainly for Apple platforms. It manages memory with automatic reference counting rather than a tracing collector, has optionals instead of null, and handles errors with `throws`. The latest release listed on the project's GitHub page is 6.4.3.[^rel]

The Swift project describes the language as general-purpose, fast, modern and safe, and says open-source Swift can be used on Linux to build Swift libraries and applications.[^about] The project's stated goal is source compatibility across all platforms, although the implementation differs between them.[^about] Check which libraries a project needs on each target before assuming that code moves between platforms.

## Memory

Swift uses Automatic Reference Counting (ARC) to track and manage memory. ARC applies only to instances of classes: structures and enumerations are value types, which are not stored and passed by reference.[^arc] Two class instances that hold strong references to each other form a strong reference cycle, and the way out is to declare one of the relationships `weak` or `unowned`.[^arc] Preferring structs and enums for plain data therefore avoids both counting costs and cycles. See [Memory Management Compared](memory_management_compared.md).

## Optionals

An optional says either there is a value, or there is not a value at all, and ensures code checks before using it.[^basics] That removes null-pointer failures in ordinary code. See [Type Systems Compared](type_systems_compared.md).

## Errors

A function marked `throws` can throw, and each call to it is marked `try`. The language guide lists four ways to handle an error: propagate it, handle it with `do`-`catch`, handle it as an optional value (`try?`), or assert that it will not occur (`try!`).[^err]

<!-- check: skip: no Swift checker in code_check; compiled and run by hand with swiftc 6.4.2 -->
```swift
enum ParseError: Error {
    case empty
    case notNumber(String)
}

func parse(_ text: String) throws -> Int {
    if text.isEmpty { throw ParseError.empty }
    guard let n = Int(text) else { throw ParseError.notNumber(text) }
    return n
}

for input in ["42", "x", ""] {
    do {
        print(try parse(input))
    } catch ParseError.notNumber(let t) {
        print("not a number: \(t)")
    } catch {
        print("error: \(error)")
    }
}
```

The program prints `42`, then `not a number: x`, then `error: empty`. See [Error Handling Compared](error_handling_compared.md).

## Choosing it

Swift is a common choice for applications on Apple platforms and a reasonable one for command-line tools and services on those platforms or Linux. Outside Apple's ecosystem, check library support first. See [Choosing a Language](choosing_a_language.md).

## References

[^rel]: The Swift project, *Releases*, swiftlang/swift on GitHub. https://github.com/swiftlang/swift/releases (accessed 2026-12-11).
[^about]: The Swift project, *About Swift*. https://www.swift.org/about/ (accessed 2026-12-11).
[^arc]: Apple Inc. and the Swift project, *The Swift Programming Language*, Automatic Reference Counting. https://raw.githubusercontent.com/swiftlang/swift-book/main/TSPL.docc/LanguageGuide/AutomaticReferenceCounting.md (accessed 2026-12-11).
[^basics]: Apple Inc. and the Swift project, *The Swift Programming Language*, The Basics. https://raw.githubusercontent.com/swiftlang/swift-book/main/TSPL.docc/LanguageGuide/TheBasics.md (accessed 2026-12-11).
[^err]: Apple Inc. and the Swift project, *The Swift Programming Language*, Error Handling. https://raw.githubusercontent.com/swiftlang/swift-book/main/TSPL.docc/LanguageGuide/ErrorHandling.md (accessed 2026-12-11).
