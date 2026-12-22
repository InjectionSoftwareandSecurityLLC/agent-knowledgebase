---
name: prototyping
description: >
  Build a throwaway prototype that answers one design question. Use when the
  maintainer wants to feel out logic, a game mechanic or a state model, or compare
  how a page could look, before building it for real.
sensitivity: public
wiki: []
external: []
---

# Prototyping

**Use this when:** trying something answers the question faster than talking about it.

## Rules
- **One prototype, one question.** Write the question at the top of the prototype itself.
- Name it clearly as a prototype, and keep it near the code it's for.
- It starts with one command or a double-click. State stays in memory. No tests, no generalising, no polish beyond what's needed to judge it.

## Steps
1. Decide which question it is: **does this logic feel right**, or **what should this look like**?
2. **Logic:** one self-contained HTML file. Put the logic in a pure script block that never touches the page, so it can be lifted into the real code. Show the whole current state, a button per action, and a few guided scenarios: the normal path, an awkward edge case, and something that should be refused. Label everything in plain words, not code.
3. **Looks:** for a new page or a big redesign, build 3 versions (5 at most) that differ in layout and emphasis, not only colour. Let each have its own layout instead of sharing one; if two come out alike, redo one. Put them on the real page with its real data, chosen by `?variant=` in the address, with a small bar to step between them that never ships. Nothing in it changes real data.
4. Hand it to the maintainer and say what to try.
5. Record the verdict, rewrite the validated part properly in the real code (it's often a mix: the header from one, the sidebar from another), and keep the prototype on a throwaway branch or delete it.

## Decisions
- If it's a change to the look of something that already exists → make one version and let the maintainer react (maintainer, 2026-12-11).
- If the question is unclear and the maintainer is away → pick the kind that suits the surrounding code and state the assumption at the top.
- If unsure → grill the maintainer.
