---
name: project_setup
description: >
  Set up a new TypeScript project on Node, or check an existing one: tsconfig,
  package.json, type checking and tests. Use when starting a TypeScript
  project, adding TypeScript to a JavaScript one, or when imports or `tsc`
  behave oddly after a TypeScript upgrade.
sensitivity: public
wiki:
  - ../../../../../wiki/engineering/languages/typescript/tsconfig_and_node.md
  - ../../../../../wiki/engineering/languages/typescript/type_system.md
  - ../../../../../wiki/engineering/web/modules_bundlers_and_build_tools.md
external: []
---

# TypeScript Project Setup

**Use this when:** a TypeScript project is created or reconfigured. Scope: Node scripts, tools and servers, and (with the bundler variant) browser apps. An existing project's own configuration wins unless asked to change it.

## Rules
- **Use the current Node LTS** (Node 26 in December 2026; `node --version` to check). Use the same version in CI.
- **`"type": "module"` in `package.json`.** Write `import`/`export`, never `require`.
- **Typecheck with `tsc --noEmit`**, exposed as `npm run typecheck`. Bundlers and Node strip the types; only `tsc` checks them.
- **`strict` is the default in TypeScript 7.** Never turn it off. Also set `noUncheckedIndexedAccess`; it is not part of `strict`.
- **`types` defaults to empty in TypeScript 7.** List what you use: `"types": ["node"]` plus `npm i -D @types/node`.
- **Match `module` to the runner.** Code run by Node: `module` and `moduleResolution` `nodenext`. Code built by a bundler: `module: esnext`, `moduleResolution: bundler`. Never `node10`, `classic` or `baseUrl` (removed in 7).
- **Keep Node-run code erasable:** `erasableSyntaxOnly` and `verbatimModuleSyntax` on; no `enum`, no parameter properties, no value namespaces. Use `import type` for types, and write the real `.ts` extension in relative imports.
- **If sources are in `src/`, set `"rootDir": "./src"`** (the default is now the tsconfig's own folder).
- **Do not run `tsc somefile.ts` in a folder with a `tsconfig.json`;** TypeScript 7 refuses unless `--ignoreConfig` is passed.
- **Dependencies:** `npm install -D typescript`; pin with the lockfile and commit it.

## Steps
1. `npm init -y`, then set `"type": "module"`, `"private": true` for apps.
2. `npm install -D typescript @types/node`.
3. Write `tsconfig.json`: `module` and `moduleResolution` per the rule above, `target: esnext`, `noEmit: true`, `erasableSyntaxOnly`, `verbatimModuleSyntax`, `rewriteRelativeImportExtensions`, `noUncheckedIndexedAccess`, `types: ["node"]`, and `include: ["src"]` with `rootDir: "./src"`.
4. Add scripts: `"typecheck": "tsc --noEmit"`, `"test": "node --test"`, and `"start": "node src/index.ts"` for Node apps.
5. Run `npm run typecheck` and `npm test`; both must pass before committing. Add them to hooks with the [commit_hooks](../commit_hooks/SKILL.md) skill.
6. Browser app: use Vite (`npm create vite@latest`) with the bundler variant, never Create React App (deprecated). See the [component_app](../../../web/component_app/SKILL.md) skill.

## Decisions
- If the project must run on a Node version without stable type stripping, or needs enums, `paths` or decorators → build with a bundler, `tsc` emit, or a loader such as `tsx` instead of running `.ts` directly.
- If `tsc` reports `TS1295` about CommonJS → add `"type": "module"` to `package.json`, or fix `module`/`verbatimModuleSyntax`.
- If an upgrade from TypeScript 5 or earlier breaks the build → move to 6.0 first and clear its deprecation warnings, then to 7.
- If a library's types are missing under `types: []` → install its `@types/*` package and add it to `types`.
- If unsure → grill the maintainer.
