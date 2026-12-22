---
title: Java and the JVM
summary: "What the JVM is, the six-month release cadence and which releases are long-term support, the garbage collectors, checked exceptions, type erasure, virtual threads and the native-code API."
sensitivity: public
skills:
  - ../../../skills/engineering/languages/learn_new_language/SKILL.md
external: []
last_verified: 2026-12-11
---

# Java and the JVM

> **In short:** Java is a statically typed, garbage-collected language that compiles to bytecode for the Java Virtual Machine. The JVM is a platform several languages target, Kotlin among them. A new Java release arrives every six months, and only some are long-term support (LTS), so a production project picks an LTS and plans its upgrades. The newest release is JDK 27; the newest LTS is Java 25.

The JVM was designed, in the words of its specification's introduction, to support multiple host architectures and to allow secure delivery of software components.[^jvms] Other languages compile for the same VM; Kotlin's documentation sets up a JVM project with its `kotlin("jvm")` Gradle plugin.[^kjvm] See [Kotlin](kotlin.md).

## Releases

The OpenJDK project ships a feature release every six months on a strict, time-based model. JDK 26 reached general availability on 2026-03-17 and JDK 27 on 2026-09-15.[^jdk] Oracle states that Java SE 8, 11, 17, 21 and 25 are LTS releases, and that the next planned LTS is Java 29 in September 2027.[^oracle] Other vendors build OpenJDK and publish their own support schedules; check the one you use. Treat a non-LTS release as a way to try features early, and move from LTS to LTS in production.

## Memory

The JVM is garbage collected. The HotSpot collector guide describes serial, parallel, G1 and Z collectors; G1 is selected by default on most hardware and operating-system configurations, and the guide advises letting the VM choose a collector and adjusting heap size before trying others.[^gc] See [Memory Management Compared](memory_management_compared.md).

## Types and generics

Java is nominally typed: a class names the interfaces it implements. Generics are erased: the Java Language Specification defines type erasure as a mapping from types that may include parameterized types or type variables to types that never do.[^jls4] One consequence is that type arguments are not available as ordinary values at run time. See [Type Systems Compared](type_systems_compared.md).

## Errors

Java has checked and unchecked exceptions. The unchecked classes are the run-time exception classes and the error classes; the checked classes are all others, and the compiler requires a method to catch or declare them.[^jls11] See [Error Handling Compared](error_handling_compared.md).

## Concurrency

Virtual threads, delivered in JDK 21 by JEP 444, are lightweight threads that the JEP says dramatically reduce the effort of writing, maintaining, and observing high-throughput concurrent applications.[^jep444] Code keeps the familiar thread-per-request style. For the general models see [Concurrency Models](../fundamentals/concurrency_models.md).

## Calling native code

JNI is the original mechanism. The Foreign Function and Memory API (JEP 454, delivered in JDK 22) aims to replace the brittle machinery of native methods and JNI with a pure-Java API.[^jep454] See [Calling Between Languages](calling_between_languages.md).

## Choosing it

Java fits long-lived server systems where a mature runtime, strong tooling and a deep library ecosystem matter, and where start-up time and footprint matter less. For a first look at what a JVM shop might use instead, see [Kotlin](kotlin.md) and [Choosing a Language](choosing_a_language.md).

## References

[^jvms]: Oracle, *The Java Virtual Machine Specification, Java SE 25 Edition*, chapter 1, Introduction. https://docs.oracle.com/javase/specs/jvms/se25/html/jvms-1.html (accessed 2026-12-11).
[^kjvm]: JetBrains, *Get started with Kotlin/JVM*, Kotlin Documentation. https://kotlinlang.org/docs/jvm-get-started.html (accessed 2026-12-11).
[^jdk]: OpenJDK, *JDK Project*. https://openjdk.org/projects/jdk/ (accessed 2026-12-11).
[^oracle]: Oracle, *Oracle Java SE Support Roadmap*. https://www.oracle.com/java/technologies/java-se-support-roadmap.html (accessed 2026-12-11).
[^gc]: Oracle, *HotSpot Virtual Machine Garbage Collection Tuning Guide*, Available Collectors (JDK 25). https://docs.oracle.com/en/java/javase/25/gctuning/available-collectors.html (accessed 2026-12-11).
[^jls4]: Oracle, *The Java Language Specification, Java SE 25 Edition*, section 4.6, Type Erasure. https://docs.oracle.com/javase/specs/jls/se25/html/jls-4.html (accessed 2026-12-11).
[^jls11]: Oracle, *The Java Language Specification, Java SE 25 Edition*, chapter 11, Exceptions. https://docs.oracle.com/javase/specs/jls/se25/html/jls-11.html (accessed 2026-12-11).
[^jep444]: Ron Pressler and Alan Bateman, *JEP 444: Virtual Threads*, OpenJDK. https://openjdk.org/jeps/444 (accessed 2026-12-11).
[^jep454]: Maurizio Cimadamore, *JEP 454: Foreign Function & Memory API*, OpenJDK. https://openjdk.org/jeps/454 (accessed 2026-12-11).
