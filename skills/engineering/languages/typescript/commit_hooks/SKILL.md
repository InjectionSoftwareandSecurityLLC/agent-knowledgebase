---
name: commit_hooks
description: >
  Set up checks that run before every commit in a Node or TypeScript project:
  formatting, type check, tests. Use when starting such a project or when
  broken code keeps getting committed.
sensitivity: public
wiki: []
external: []
---

# Commit Hooks for Node Projects

**Use this when:** the project has a `package.json`. The general rules are in [guardrails](../../../practices/guardrails/SKILL.md).

## Steps
1. Find the package manager from its lock file (`package-lock.json`, `pnpm-lock.yaml`, `yarn.lock`, `bun.lock` or `bun.lockb`) and use it throughout. The commands below are for npm.
2. Check for hooks, a formatter and scripts that already exist. Extend them rather than adding a second set.
3. Install: `npm i -D husky lint-staged prettier`, then `npx husky init`. That adds a `prepare` script and a `.husky/pre-commit` that runs `npm test`.
4. Set `.husky/pre-commit` to the checks the project has, fastest first. Leave out any script that doesn't exist, and tell the maintainer.
   ```
   npx lint-staged
   npm run typecheck
   npm test
   ```
5. Add `.lintstagedrc`, so only staged files are formatted:
   ```json
   { "*": "prettier --ignore-unknown --write" }
   ```
6. If there's no formatter config, ask for the maintainer's style once, or keep the defaults.
7. **Prove it:** commit something clean and see it pass, then try to commit a type error and see it refused. Remove the error.
8. Run the same commands in CI, since a hook can be skipped.

## Decisions
- If the hook takes more than a few seconds → keep formatting and types here and move the tests to CI.
- If formatting would touch the whole codebase → do that once, in a commit of its own.
- If unsure → grill the maintainer.
