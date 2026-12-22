---
title: Ruby
summary: "What Ruby is for, its everything-is-an-object model, how its garbage collector works, and the current release."
sensitivity: public
skills:
  - ../../../skills/engineering/languages/learn_new_language/SKILL.md
external: []
last_verified: 2026-12-11
---

# Ruby

> **In short:** Ruby is an object-oriented scripting language created by Yukihiro Matsumoto, in which methods and instance variables belong to all of its types, numbers included. It is garbage collected. The stable release on the official download page is 4.0.10, and a 4.1 preview series is in progress.

The official description says Ruby's creator, Yukihiro "Matz" Matsumoto, blended parts of his favorite languages, and that he wanted a scripting language more powerful than Perl and more object-oriented than Python, which he remembers as Python 2.[^about] The same page says Ruby follows Smalltalk's influence by giving methods and instance variables to all of its types, so that the rules applying to objects apply to all of Ruby. The downloads page lists 4.0.10 as the current stable version.[^dl] The news page lists a Ruby 4.1.0-preview2 release, which introduces Ractor local GC and Windows support of YJIT among other changes; a preview is not for production.[^news]

## Memory

Ruby's `GC` module provides an interface to a mark-and-sweep garbage collection mechanism.[^gc] Application code rarely touches it. A leak in a garbage-collected program is usually a retained reference, such as a long-lived cache or constant, rather than a collector problem. See [Memory Management Compared](memory_management_compared.md).

## Types and errors

See [Type Systems Compared](type_systems_compared.md) and [Error Handling Compared](error_handling_compared.md) for how languages in general differ; consult Ruby's own documentation for its specifics, which this article does not restate.

## Concurrency

Ruby's about page says it features OS independent threading.[^about] The 4.1 preview announcement mentions Ractor local GC, so Ractors are still being worked on.[^news] Check the current documentation before relying on parallelism in CPU-bound code.

## Choosing it

Ruby suits web applications and scripts where programmer productivity matters most, and teams that already know it. It is a weak fit for CPU-bound, low-latency or tiny-footprint work. For a comparison with a similar scripting language, see [Python](python/README.md). See also [Choosing a Language](choosing_a_language.md).

## References

[^about]: Ruby core team, *About Ruby*. https://www.ruby-lang.org/en/about/ (accessed 2026-12-11).
[^dl]: Ruby core team, *Download Ruby*. https://www.ruby-lang.org/en/downloads/ (accessed 2026-12-11).
[^news]: Ruby core team, *Ruby News*. https://www.ruby-lang.org/en/news/ (accessed 2026-12-11).
[^gc]: Ruby core team, *GC*, Ruby documentation. https://docs.ruby-lang.org/en/master/GC.html (accessed 2026-12-11).
