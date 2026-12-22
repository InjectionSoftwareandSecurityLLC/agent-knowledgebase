---
name: diagnosing_bugs
description: >
  A loop for finding the cause of hard bugs and performance regressions. Use
  when something is broken, throwing, flaky or slow and the cause isn't
  obvious, or the maintainer says "debug this".
sensitivity: public
wiki:
  - ../../../../wiki/engineering/practices/debugging_systematically.md
external: []
---

# Diagnosing Bugs

**Use this when:** the cause isn't obvious from the error itself. Scope: **universal.**

## Rules
- **Get a red loop before forming a theory:** one command, already run, that fails on this exact symptom and will pass once it's fixed. It must be repeatable, take seconds, and run unattended.
- Change one thing at a time.
- Replace secrets with `<REDACTED>` in every command, output and captured file you show.

## Steps
1. **Build the loop.** Try, in this order: a failing test; an HTTP script against a dev server; a CLI run compared with known-good output; a headless browser script; a replayed capture of a real request; a small harness around the faulty path; many random inputs; `git bisect run` between a good and a bad version; old and new versions run side by side. Last resort: if a person has to click, a [short script](person_loop_template.sh) that tells them each step and records what they saw.
2. **Tighten it.** Make it faster, assert the specific symptom, and pin time, randomness and network. For a flaky bug, raise the failure rate (repeat, parallelise, add stress) until it fails often enough to work with.
3. **Confirm it's the reported bug,** not a neighbour. Then cut inputs, config and steps one by one, re-running each time. Done when removing anything left makes it pass.
4. **List 3–5 ranked causes,** each with a prediction: "if X is the cause, changing Y makes it go away". Drop any cause that predicts nothing. Show the maintainer the list and carry on without waiting (maintainer, 2026-12-10).
5. **Probe** the top prediction. Prefer a debugger or REPL, then targeted logs tagged with one unique prefix (`[DEBUG-a4f2]`). For slowness, measure a baseline first, then bisect.
6. **Turn the small repro into a failing test** where it exercises the real bug pattern, and watch it fail. If you broke something on purpose to make it fail, compare with a clean copy to prove the break is really there. Then fix it and watch it pass. Re-run the original loop from step 1 as well.
7. **Clean up:** search for the debug prefix and remove every hit, delete throwaway harnesses, and state the confirmed cause in the commit message.

## Decisions
- If no loop can be built → stop, list what was tried, and ask the maintainer for access, a captured artifact, or permission to add temporary logging.
- If no test can reach the real bug pattern → report that as a finding; see [module_design](../module_design/SKILL.md).
- If unsure → grill the maintainer.
