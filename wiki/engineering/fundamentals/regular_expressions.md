---
title: Regular Expressions
summary: "What regexes match, the automaton-versus-backtracking split that decides whether a pattern is safe on untrusted input, catastrophic backtracking as a real denial-of-service risk, and when not to reach for a regex at all."
sensitivity: public
skills:
  - ../../../skills/engineering/fundamentals/write_parser/SKILL.md
external: []
last_verified: 2026-12-11
---

# Regular Expressions

> **In short:** A regular expression describes a set of strings as a pattern. The danger is not the syntax but the engine: most mainstream languages use a *backtracking* matcher, where some patterns take exponential time on certain inputs — *catastrophic backtracking*, a real denial-of-service vector when the pattern or the input comes from outside. Automaton-based engines (RE2, Go's `regexp`, Rust's `regex`) match in time linear in the input and don't have this failure, at the cost of dropping backreferences. Use a regex for genuinely regular patterns; reach for a parser when structure nests.

A regex is a compact language for matching strings. `^\d{3}-\d{4}$` matches a seven-digit phone number with a dash; `\bword\b` matches a whole word. The syntax is broadly shared across languages, with dialect differences. What varies far more — and matters far more — is how the engine runs it.

## Two kinds of engine

There are two fundamentally different ways to match, and they have different worst cases.[^cox]

- **Backtracking** (Perl, PCRE, Python's `re`, Java, JavaScript, .NET): tries one way to match, and on failure backs up and tries another. Simple to implement and supports features like backreferences, but "in the worst case, there can be exponentially many possible execution paths, leading to very slow run times".[^cox]
- **Finite-automaton** (Thompson NFA; RE2, Go's `regexp`, Rust's `regex`): tracks the set of all states reachable at once, so "large input strings can be processed in linear time".[^cox] The trade-off: it cannot support backreferences (which make the language non-regular).

Russ Cox's measurements show the automaton approach is "a dramatic improvement over the exponential time required by the backtracking approach" on adversarial patterns.[^cox]

## Catastrophic backtracking

The practical consequence: a backtracking engine can hang on a short input. The classic shape is nested or overlapping quantifiers, such as `(a+)+$` applied to a string of `a`s followed by a non-matching character. The engine tries exponentially many ways to split the `a`s before concluding failure.

<!-- check: run -->
```python
import re, time
pat = re.compile(r"(a+)+$")
s = "a" * 25 + "!"            # 25 a's then a non-match
start = time.perf_counter()
print(bool(pat.search(s)))
print(f"took > 0.1s: {time.perf_counter() - start > 0.1}")
```
<!-- check: output -->
```text
False
took > 0.1s: True
```

Twenty-five characters, and the match already takes a noticeable fraction of a second; add a few more `a`s and it is seconds, then minutes. If either the pattern or the subject can come from an attacker, this is a denial-of-service bug (a "ReDoS").

**Defences, in order of preference:**
- **Use a linear-time engine** for anything touching untrusted input — Go's `regexp`, Rust's `regex`, or RE2 bindings. The problem simply does not exist there.
- On a backtracking engine, **avoid nested quantifiers** and overlapping alternations; anchor patterns; and prefer **possessive quantifiers** or atomic groups where available, which match "without establishing any backtracking points".[^poss]
- **Bound the work**: cap input length and apply a match timeout.

## When not to use a regex

A regex matches *regular* languages — flat patterns with no arbitrary nesting. It cannot correctly match balanced brackets, parse HTML or JSON, or validate nested structure, because those need to count depth. Trying leads to patterns that are wrong at the edges and impossible to maintain. When the thing has structure that nests, use a real parser ([parsers and compilers](parsers_and_compilers.md)). A good rule: if you are adding a third level of nested groups to *handle one more case*, stop and write a parser.

Regexes are also often the wrong tool for jobs a plain string operation does better: a `split` on a delimiter, a `startswith`/`endswith`, or a substring search are clearer and faster than a pattern.

## Footnotes

[^cox]: Russ Cox, *Regular Expression Matching Can Be Simple And Fast (but is slow in Java, Perl, PHP, Python, Ruby, ...)*, 2007. https://swtch.com/~rsc/regexp/regexp1.html (accessed 2026-12-11).
[^poss]: Python Software Foundation, *re — Regular expression operations* (possessive quantifiers), Python 3.15 documentation. https://docs.python.org/3/library/re.html (accessed 2026-12-11).
