---
name: spec_and_slices
description: >
  Turn an agreed idea into a short spec and a set of small, ordered pieces of
  work that each deliver something working. Use when a feature or refactor is
  too big for one session, or will be shared between agents.
sensitivity: public
wiki: []
external: []
---

# Spec and Slices

**Use this when:** the decisions are made and the work needs a plan. If decisions are still open, grill first.

## Rules
- **Each slice runs through every layer** (data, logic, interface, tests) and can be shown working on its own. It fits in one fresh session.
- **Each slice names what blocks it.** Any slice with nothing blocking it can start.
- Describe behaviour, not file paths or code, which go stale. Exception: a snippet from a prototype that states a decision better than words.
- Put slices where the project already tracks work. In the knowledgebase that's `core/tasks.md`; elsewhere, see [track_work](../track_work/SKILL.md).

## Steps
1. **Spec,** from what's already settled, without interviewing again: the problem and the solution as the user sees them; what each kind of user can do; decisions made; where it will be tested; what's out of scope.
2. Look for a small refactor that makes the rest easy, and put it first.
3. **Slice it.** For each: a title, what blocks it, what it delivers, and how to tell it's done.
4. Show the maintainer the numbered list and adjust the size and order until they approve.
5. Build it with [build_from_slices](../build_from_slices/SKILL.md).

## Decisions
- If one mechanical change touches the whole codebase (e.g. a rename) → don't slice by feature. Add the new form beside the old, move callers over in batches that each keep the build passing, then delete the old form.
- If unsure → grill the maintainer.
