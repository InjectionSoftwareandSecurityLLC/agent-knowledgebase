---
name: module_design
description: >
  Design deep modules: a lot of behaviour behind a small interface. Use when
  designing or improving an interface, deciding where to split code, finding
  refactors worth doing, or making code easier to test and for agents to
  navigate.
sensitivity: public
wiki: []
external: []
---

# Module Design

**Use this when:** shaping an interface, or looking for refactors that pay off. Scope: any language, any size from a function to a package.

## Terms
- **Interface:** everything a caller must know: types, but also ordering, error cases, configuration and performance.
- **Deep module:** a lot of behaviour behind a small interface. **Shallow:** the interface is nearly as complicated as the code behind it.
- **Seam:** the place where an interface sits, so behaviour can be swapped without editing there. **Adapter:** one concrete thing that fits a seam.

## Rules
- Aim for fewer methods, simpler parameters, and more hidden inside.
- **Deletion test:** imagine the module gone. If the complexity vanishes, it was a pass-through, so remove it. If it reappears in every caller, the module earns its place.
- **The interface is where tests go.** Wanting to test past it means the shape is wrong.
- **One adapter is a guess; two make a seam real.** Add a seam only where something actually varies (production and a test stand-in count as two).
- Take dependencies as arguments, and return results rather than causing side effects.

## Steps: deepening a cluster of shallow modules
1. Sort its dependencies: pure computation (merge freely); has a local stand-in (test with the stand-in); your own remote service (a seam, with a network adapter and an in-memory one); a third party (pass it in, mock it in tests).
2. Sketch at least two clearly different interfaces: the smallest possible, and the one that makes the commonest call trivial. Compare how much each hides and where future changes would land, then recommend one. For an interface that will be hard to change, do the [fuller version](design_it_twice.md).
3. Write tests at the new interface, then delete the old tests of the pieces inside it.

## Decisions
- If the design will be hard to change later (public addresses, saved file formats, anything others build on) → show the maintainer two or three options with your pick, and wait. Decide everything else yourself and say what you chose (maintainer, 2026-12-11).
- If you don't know which code to reshape → [find_refactors](../find_refactors/SKILL.md).
- If a boundary keeps being crossed → have a checker enforce it ([guardrails](../guardrails/SKILL.md)).
- If the refactor spans many files → plan it with [spec_and_slices](../spec_and_slices/SKILL.md).
- If unsure → grill the maintainer.
