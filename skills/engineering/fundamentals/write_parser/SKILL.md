---
name: write_parser
description: >
  Turn text into structure correctly: scan into tokens, parse tokens into a
  tree with recursive descent, and never use a regex for nesting input. Use
  when reading a config, query, protocol or small language of your own.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/fundamentals/parsers_and_compilers.md
  - ../../../../wiki/engineering/fundamentals/regular_expressions.md
external: []
last_verified: 2026-12-11
---

# Write a Parser

**Use this when:** reading a config format, query syntax, wire protocol, template, or a small expression language of your own.

## Rules
- **Use an existing parser for any standard format** (JSON, YAML, TOML, a known protocol). Write your own only for a language that is genuinely yours.
- **Don't parse nesting input with a regex.** A regex recognises flat tokens (a number, an identifier); it cannot match balanced brackets or nested structure. Nesting → a parser.
- **Separate scanning from parsing.** First turn characters into a clean token stream (discard whitespace/comments); then build structure from tokens. Don't mix the two levels.
- **Write the grammar down** before coding — it's the contract, and it tells you whether the input nests (parser) or is flat (regex/split).
- **Recursive descent for hand-written parsers:** one function per grammar rule, calling the functions for nested rules. It maps to the grammar and debugs easily.
- **For untrusted input, use a linear-time regex engine** (Go `regexp`, Rust `regex`, RE2) for the token level, and bound input size — avoid catastrophic backtracking.
- **Report errors with position** (line, column) and keep going where you can, rather than failing on the first problem.

## Steps
1. Decide: standard format (use a library) or your own (continue).
2. Write the grammar; confirm it nests before hand-rolling.
3. Write a scanner producing tokens with positions.
4. Write a recursive-descent parser building an AST; one function per rule.
5. Walk the AST for the actual work (interpret/validate/transform); test with malformed input, not just valid input.

## Decisions
- If the input is flat (one token, a delimited list) → a regex or split, not a parser.
- If the format is standard → a maintained library, not your own parser.
- If unsure → grill the maintainer.
