---
title: Kotlin
summary: "What Kotlin is, its null-safe type system, unchecked exceptions, coroutines, multiplatform targets, and the current 2.5 release line."
sensitivity: public
skills:
  - ../../../skills/engineering/languages/learn_new_language/SKILL.md
external: []
last_verified: 2026-12-11
---

# Kotlin

> **In short:** Kotlin is a statically typed language, developed by JetBrains, that runs on the JVM and also targets other platforms. Its main design differences from Java are nullability in the type system, unchecked-only exceptions, and coroutines for concurrency. The current release is 2.5.0 (2 December 2026).

Kotlin's release page lists 2.5.0 as released on December 2, 2026, with a support window to June 2, 2028; the 2.4 line was released June 3, 2026.[^rel] The 2.5.0 release is described as one in which Kotlin/Wasm is Stable.[^new25] The release page also notes that bug-fix releases go to each release line within its active support window.[^rel] Pin the compiler version in the build.

## Null safety

Kotlin's documentation says it explicitly supports nullability as part of its type system, so you declare which variables may be null, and the compiler enforces that non-null variables cannot hold null.[^null] The only possible causes of a `NullPointerException` in Kotlin are an explicit throw, the not-null assertion operator `!!`, some initialization inconsistencies, and Java interoperation.[^null] That last cause is the practical one: values coming from Java code have no null information. See [Type Systems Compared](type_systems_compared.md).

## Exceptions

Kotlin treats all exceptions as unchecked by default: you can catch them, but the compiler never forces you to.[^exc] Compare [Java and the JVM](java_and_the_jvm.md) and [Error Handling Compared](error_handling_compared.md).

## Coroutines

Kotlin's answer to threads being heavy is coroutines, which let you write asynchronous code in a sequential style using suspending functions. They are lightweight alternatives to threads that can suspend without blocking system resources. Most of the features come from the `kotlinx.coroutines` library.[^coro] For the models compared across languages see [Concurrency Models](../fundamentals/concurrency_models.md).

## Where it runs

Kotlin Multiplatform, an open-source JetBrains technology, enables sharing code across Android, iOS, desktop, web and server.[^kmp] On the JVM, Kotlin is designed with Java interoperability in mind: existing Java code can be called from Kotlin, and Kotlin code can be used from Java.[^interop] That makes file-by-file adoption in an existing Java project practical.

## Choosing it

Kotlin is the natural choice on Android and for JVM teams that want null safety and less ceremony than Java. It adds little where nothing in your stack touches the JVM or a platform it targets. See [Choosing a Language](choosing_a_language.md).

## References

[^rel]: JetBrains, *Kotlin release process*, Kotlin Documentation. https://kotlinlang.org/docs/releases.html (accessed 2026-12-11).
[^new25]: JetBrains, *What's new in Kotlin 2.5.0*, Kotlin Documentation. https://kotlinlang.org/docs/whatsnew25.html (accessed 2026-12-11).
[^null]: JetBrains, *Null safety*, Kotlin Documentation. https://kotlinlang.org/docs/null-safety.html (accessed 2026-12-11).
[^exc]: JetBrains, *Exception and error handling*, Kotlin Documentation. https://kotlinlang.org/docs/exceptions.html (accessed 2026-12-11).
[^coro]: JetBrains, *Coroutines*, Kotlin Documentation. https://kotlinlang.org/docs/coroutines-overview.html (accessed 2026-12-11).
[^interop]: JetBrains, *Calling Java from Kotlin*, Kotlin Documentation. https://kotlinlang.org/docs/java-interop.html (accessed 2026-12-11).
[^kmp]: JetBrains, *What is Kotlin Multiplatform*, Kotlin Multiplatform Documentation. https://kotlinlang.org/docs/multiplatform/kmp-overview.html (accessed 2026-12-11).
