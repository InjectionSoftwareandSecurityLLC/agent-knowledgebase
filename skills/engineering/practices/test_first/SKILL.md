---
name: test_first
description: >
  Test-driven development, and what makes a test worth keeping. Use when
  building or fixing something test-first, adding tests to existing code, or
  reviewing tests.
sensitivity: public
wiki: []
external: []
---

# Test First

**Use this when:** writing or judging tests. It doesn't require every project to have them: follow the project's own practice.

## Rules
- **Test behaviour through the public interface.** A good test reads like a line of the spec ("a user can check out with a valid cart") and survives a refactor.
- **Choose where to test before writing any.** List the interfaces you'd test at, with what each catches and misses. Early on in a project, the maintainer confirms the list. Once the choices are proving sound, pick them yourself and say what you picked (maintainer, 2026-12-10).
- **Expected values come from somewhere independent:** a known literal, a worked example, the spec. Recomputing them the way the code does proves nothing.
- **Mock only at the edges of the system:** outside services, time, randomness, sometimes the database or files. Use the project's own modules for real.
- **Give each outside service its own named functions** (`get_user`, `create_order`) rather than one general fetch, so each stand-in returns one shape.
- Verify through the interface too: create a user, then fetch the user, rather than querying the table.

Examples of good and bad tests: [examples](examples.md).

## Steps
1. Write one failing test and watch it fail for the right reason.
2. Write only enough code to pass it.
3. Repeat with the next behaviour, using what the last one taught you. One test and one piece of code at a time, never all the tests up front.
4. Refactor afterwards, at [review](../change_review/SKILL.md), with the tests passing.

## Decisions
- If a test breaks on a refactor that changed no behaviour → it's tied to the implementation; rewrite it at the interface. Other signs: it counts calls, tests private functions, or its name says how instead of what.
- If something is hard to test → pass its dependencies in, return results instead of side effects, or reshape it with [module_design](../module_design/SKILL.md).
- If unsure → grill the maintainer.
