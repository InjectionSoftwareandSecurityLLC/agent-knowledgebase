---
title: Parsers and Compilers
summary: "The pipeline every language tool shares — scanning text into tokens, parsing tokens into a tree, then walking the tree — and how to apply it to your own small languages, config and protocols instead of reaching for a fragile regex."
sensitivity: public
skills:
  - ../../../skills/engineering/fundamentals/write_parser/SKILL.md
external: []
last_verified: 2026-12-11
---

# Parsers and Compilers

> **In short:** Turning text into something a program can act on happens in stages: a **scanner** groups characters into tokens, a **parser** builds a tree from the tokens according to a grammar, and later stages walk that tree to interpret, check or compile it. You meet this pipeline whenever you read a config format, a query, a protocol or a little expression language — and knowing it keeps you from trying to do structured parsing with a regex, which can't handle nesting.

Most programmers don't write a full compiler, but nearly all of us write parsers: for a config file, a search syntax, a wire protocol, a template or a small expression language. They all follow the same shape.

## The pipeline

Robert Nystrom lays the stages out plainly.[^ci]

1. **Scanning (lexing).** "The first step is scanning, also known as lexing".[^ci] The scanner reads the raw characters and groups them into *tokens* — the "words" of the language. "Some tokens are single characters, like `(` and `,`. Others may be several characters long, like numbers".[^ci2] Whitespace and comments are usually discarded here.
2. **Parsing.** "A parser takes the flat sequence of tokens and builds a tree structure that mirrors the nested nature of the grammar".[^ci3] This tree — an abstract syntax tree (AST) — is where nesting is represented: a function call containing an expression containing another call. This is the step a regex cannot do, because nesting needs a stack, not a flat pattern.
3. **Walking the tree.** Everything after parsing operates on the AST: checking it for errors, interpreting it directly, or lowering it toward machine code. A single-pass tool may "interleave parsing, analysis, and code generation",[^ci4] but conceptually the tree is the hinge.

The difference between an *interpreter* and a *compiler* is only what the last stage does: an interpreter walks the tree (or a bytecode form of it) and performs the actions now; a compiler emits code in another language to perform them later.

## Grammars

A grammar is the set of rules that says what token sequences are valid and how they nest — the parser's specification. Most programming and data languages are described by a context-free grammar, often written in a BNF-like notation. The grammar is worth writing down even for a small language: it is the contract the scanner and parser implement, and it tells you immediately whether the language nests (needs a parser) or is flat (a regex or split may do).

## Writing your own

For hand-written parsers, **recursive descent** is the usual choice: one function per grammar rule, each calling the functions for the rules nested inside it. It maps directly onto the grammar, is easy to debug, and handles nesting naturally. For anything beyond a small language, a parser generator or a parser-combinator library saves work and gets the edge cases right.

Two rules save the most pain:
- **Separate scanning from parsing.** Get a clean token stream first; don't mix character-level and structure-level logic.
- **Don't parse structured, nesting input with a regex.** A regex is the right tool for recognising a flat token (a number, an identifier); it is the wrong tool for the tree. See [regular expressions](regular_expressions.md), and the [write a parser](../../../skills/engineering/fundamentals/write_parser/SKILL.md) skill.

Prefer an existing, well-tested parser for any standard format (JSON, YAML, a known protocol); see [serialization formats](../data/serialization_formats.md). Write your own only for a language that is genuinely yours.

## Footnotes

[^ci]: Robert Nystrom, *Crafting Interpreters*, "A Map of the Territory" (Scanning). https://craftinginterpreters.com/a-map-of-the-territory.html (accessed 2026-12-11).
[^ci2]: Nystrom, *Crafting Interpreters*, "A Map of the Territory" (tokens). https://craftinginterpreters.com/a-map-of-the-territory.html (accessed 2026-12-11).
[^ci3]: Nystrom, *Crafting Interpreters*, "A Map of the Territory" (Parsing). https://craftinginterpreters.com/a-map-of-the-territory.html (accessed 2026-12-11).
[^ci4]: Nystrom, *Crafting Interpreters*, "A Map of the Territory" (single-pass compilers). https://craftinginterpreters.com/a-map-of-the-territory.html (accessed 2026-12-11).
