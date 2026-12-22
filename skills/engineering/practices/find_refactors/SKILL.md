---
name: find_refactors
description: >
  Look over a codebase for the few restructurings worth doing, show each as a
  before-and-after, and let the maintainer pick one. Use when code has become hard
  to change, follow or test, or the maintainer asks what to clean up.
sensitivity: public
wiki: []
external: []
---

# Find Refactors Worth Doing

**Use this when:** the question is *where* to improve the structure. Once a spot is chosen, [module_design](../module_design/SKILL.md) covers *how*, and its terms are used here.

## Rules
- **Look where the code is changing.** A refactor pays off through later changes, so tidy code nobody touches comes last.
- **Suggest, don't start.** The maintainer picks before any interface is designed or any code is moved.
- **Don't reopen settled choices.** Read the project's decision records first. Raise one again only if it's causing real trouble, and say so.
- Name things in the project's own words ([shared_language](../shared_language/SKILL.md)).

## Steps
1. **Choose where to look:** the area the maintainer named, or the files that come up most in recent history (`git log --name-only`).
2. **Read through it and note where it's hard going:** one idea spread over many small files; an interface as complicated as the code behind it; small functions split out for testing while the bugs sit in how they're called; modules that reach into each other; parts with no tests, or that are hard to test.
3. **Apply the deletion test** to each suspect. Keep it if removing or merging the module would gather the complexity in one place. Drop it if the complexity would only move.
4. **Show the candidates,** best first. For each: the files, the trouble it causes now, what would change, a small before-and-after picture, what gets easier to change and test, and a strength: **strong**, **worth exploring** or **speculative**. If there are several, make a page with diagrams ([layout](report_layout.md)).
5. Say which you'd do first and why, then let the maintainer choose.
6. Talk the chosen one through ([grill](../../../../core/skills/grill/SKILL.md)), design it, and plan it with [spec_and_slices](../spec_and_slices/SKILL.md) if it's large.

## Decisions
- If the maintainer turns one down for a lasting reason → offer to record it, so it isn't suggested again.
- If nothing is strong → say so. No refactor is a fine result.
- If unsure → grill the maintainer.
