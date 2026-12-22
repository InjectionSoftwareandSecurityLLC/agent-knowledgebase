---
name: package_boundaries
description: >
  Make each package in a TypeScript project reachable only through its public
  files, and have a check enforce it. Use when an app is growing, parts import
  each other's insides, or agents will be adding code to it.
sensitivity: public
wiki: []
external: []
---

# Package Boundaries in TypeScript

**Use this when:** an app has, or should have, several parts with clear edges. The ideas are in [module_design](../../../practices/module_design/SKILL.md). A small site doesn't need it.

## The shape

```
src/packages/<name>/
  index.ts     public: import this from outside
  client.ts    public too; several small entry files are fine
  lib/         private
  tests/       private; tests import the public files only
```

## Rules
- **Files at a package's root are public. Anything in a subfolder is private.**
- Inside a package, files import each other freely. Tests use the public files, as any caller would.
- No import circles. Packages sit side by side, never inside one another.
- Several small public files beat one that re-exports everything.

## Steps
1. Check the TypeScript version. The checker, dependency-cruiser, **can't read TypeScript 7.0** (tried 2026-12-10 with 18.9.1). It passes having looked at nothing. It asks for a version below 7.0, or 7.1 and up; 6.0.3 worked.
2. Install it: `npm i -D dependency-cruiser`, or the project's own package manager. If it already has a config, merge the rules in.
3. Copy [dependency_cruiser.config.cjs](dependency_cruiser.config.cjs) to the project root as `.dependency-cruiser.cjs` and set `PACKAGES_ROOT`.
4. Add a script, `"lint:boundaries": "depcruise src"`, and run it wherever the type check runs (commit hook and CI).
5. **Prove it:** run it clean and check that it reports **more than 0 modules**. Import something from a `lib/` folder in a test, see it fail, and undo that.
6. Write a short `README.md` in the packages folder with the shape and the rules, and point to it from the project's `AGENTS.md`.

## Decisions
- If the existing code breaks the rules in many places → add the rules for new packages first and move old code in over time.
- If some packages must never depend on others (the interface on billing, say) → add that as a rule. The config has a commented example.
- If unsure → grill the maintainer.
