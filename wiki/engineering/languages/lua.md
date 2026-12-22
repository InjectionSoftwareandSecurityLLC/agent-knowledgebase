---
title: Lua
summary: "What Lua is for, its tables, register-based virtual machine and incremental garbage collector, how it embeds in C programs through a stack, and the current 5.5 release."
sensitivity: public
skills:
  - ../../../skills/engineering/languages/learn_new_language/SKILL.md
external: []
last_verified: 2026-12-11
---

# Lua

> **In short:** Lua is a small, embeddable scripting language, meant to live inside another program (a game, an editor, a network device) and to be configured and scripted from C. It has one main data structure, the table, a garbage collector, and a C API built around a stack. The current release is 5.5.1.

Lua's own site describes it as a powerful, efficient, lightweight, embeddable scripting language that supports procedural, object-oriented, functional, data-driven and data-description styles. It is dynamically typed, runs by interpreting bytecode on a register-based virtual machine, and has automatic memory management with incremental garbage collection.[^about] The versions page lists Lua 5.5, released 22 Dec 2025, whose main new features include declarations for global variables, named vararg tables, more compact arrays and major garbage collections done incrementally; the current release is 5.5.1, released 03 Aug 2026.[^versions]

## Tables

Lua combines simple procedural syntax with data-description constructs based on associative arrays.[^about] The table is Lua's main data structure and serves for both array-like and dictionary-like data. In the example the first element is `t[1]`, because sequences count from 1:

<!-- check: skip: no Lua checker in code_check; run by hand with Lua 5.5.1 -->
```lua
local t = { "a", "b", name = "x" }
print(#t, t[1], t.name)
print(pcall(function() error("boom") end))
```

That prints `2`, `a` and `x` on one line, then `false` and an error message with the file and line. Remember the 1-based indexing when porting from other languages. See [Type Systems Compared](type_systems_compared.md).

## Errors

A function calls `error` to raise an error with a message as the error object, and `pcall` calls a function in protected mode: an error inside is not propagated, and `pcall` returns a status code instead.[^manual] See [Error Handling Compared](error_handling_compared.md).

## Embedding

The C API exchanges values with Lua through a virtual stack: Lua uses a virtual stack to pass values to and from C.[^manual] A host program pushes arguments onto that stack, calls a function, and reads the results back off it. See [Calling Between Languages](calling_between_languages.md).

## Choosing it

Lua is the right choice for adding scripting or configuration to a program you already control, and a poor choice for a large standalone application with a big library ecosystem. See [Choosing a Language](choosing_a_language.md).

## References

[^about]: PUC-Rio, *About Lua*. https://www.lua.org/about.html (accessed 2026-12-11).
[^versions]: PUC-Rio, *Lua: version history*. https://www.lua.org/versions.html (accessed 2026-12-11).
[^manual]: Roberto Ierusalimschy, Luiz Henrique de Figueiredo and Waldemar Celes, *Lua 5.5 Reference Manual*. https://www.lua.org/manual/5.5/manual.html (accessed 2026-12-11).
