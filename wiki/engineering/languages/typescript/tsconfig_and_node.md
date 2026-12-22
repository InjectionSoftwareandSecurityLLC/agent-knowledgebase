---
title: tsconfig and Running TypeScript on Node
summary: What the main tsconfig options do, what changed in TypeScript 6 and 7, and how Node runs .ts files by stripping types.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/typescript/project_setup/SKILL.md
  - ../../../../skills/engineering/languages/typescript/types_that_help/SKILL.md
external: []
last_verified: 2026-12-11
---

# tsconfig and Running TypeScript on Node

> **In short:** `tsconfig.json` tells the compiler how strict to be and how imports resolve. Today it is usually a type checker only (`noEmit`), because bundlers and Node itself turn `.ts` into JavaScript. Node 26 runs `.ts` files directly by erasing the types, so the code must use only syntax that disappears cleanly, and Node never reads the tsconfig.

## Versions in December 2026

TypeScript 7.0 was released in June 2026. It is a native port of the compiler, installed from the same `typescript` package on npm, and the `tsc` command is still the entry point.[^ts7] Node 26 is the current Long-Term Support line, and Node 24 is also in LTS.[^nodereleases] Where this page names a default, it means the TypeScript 7 default.

TypeScript 7 is made to match TypeScript 6.0 for type checking and for the command line. It adopts 6.0's new defaults and turns the flags 6.0 deprecated into hard errors.[^ts7] If a project is still on an older version, the upgrade is easier in two steps, 6.0 first.

## What changed in the defaults

| Option | Default now |
|---|---|
| `strict` | on |
| `module` | `esnext` |
| `target` | the stable ECMAScript version just before `esnext` |
| `noUncheckedSideEffectImports` | on |
| `types` | `[]`: no `@types` packages are loaded unless listed |
| `rootDir` | the folder holding `tsconfig.json` |

These come from the TypeScript 7.0 announcement.[^ts7]

Two of these surprise people. With `types` empty, code that uses Node's globals or `node:` modules fails to compile until `"types": ["node"]` is added. With `rootDir` at the config's own folder, a project whose sources live in `src/` must say `"rootDir": "./src"` to keep the same output layout.[^ts7]

Removed outright in 7.0: `target: es5`, `moduleResolution: node10` and `classic`, `baseUrl`, the `amd`/`umd`/`systemjs` module kinds, and turning off `esModuleInterop` or `alwaysStrict`.[^ts7] Also, when a `tsconfig.json` exists in the current directory, `tsc` refuses file paths on the command line unless `--ignoreConfig` is given.[^ts7]

## The options that matter

**Strictness.** `strict` turns on a family of checks (`strictNullChecks`, `noImplicitAny`, `strictFunctionTypes` and others), and later versions may add more to it.[^tsconfig] Two worthwhile checks are *not* in that family and must be switched on separately:

- `noUncheckedIndexedAccess` adds `undefined` to a property read through an index signature, so `env.NODE_ENV` is `string | undefined` instead of `string`.[^tsconfig]
- `exactOptionalPropertyTypes` makes an optional property mean "absent or this type", so assigning `undefined` to it is an error.[^tsconfig]

**Modules.** Pick `module` and `moduleResolution` to match whatever will actually run the code:[^tsconfig]

| Code runs in | Use |
|---|---|
| Node directly | `module: nodenext` (resolution follows it) |
| A bundler (Vite and similar) | `module: esnext` or `preserve`, `moduleResolution: bundler` |

`bundler` resolution supports `package.json` `imports` and `exports` like the Node modes do, but never demands file extensions on relative imports.[^tsconfig] Node does demand them, so under `nodenext` you write `./util.ts` or `./util.js`, not `./util`.[^nodets]

**Separate transpilers.** When Vite, esbuild or Node convert one file at a time, they can't see the whole type system. `isolatedModules` makes TypeScript warn about code such a tool would mis-handle, without changing output.[^tsconfig] `verbatimModuleSyntax` is stricter and simpler: an import or export without a `type` modifier is kept as written, and one with it is erased. What you write is what runs.[^tsconfig]

**Emit.** `noEmit` makes `tsc` a pure checker, leaving conversion to another tool.[^tsconfig] That is the normal setup for an app, and for scripts run by Node.

**`skipLibCheck`** skips type checking of `.d.ts` files, which saves time but can hide conflicts between two libraries' declarations.[^tsconfig] It is a speed-for-accuracy trade, not a default to adopt without thought.

## Running `.ts` on Node

From Node 22.18 and 24.3 the type-stripping feature runs without a warning, and it is marked stable as of 25.2 and 24.12.[^nodets] A file such as `node index.ts` just works, with these limits:[^nodets]

- Node **replaces types with whitespace** and does no type checking. Run `tsc --noEmit` separately.
- It supports only **erasable syntax**. Enums, parameter properties, namespaces holding values and import aliases fail with `ERR_UNSUPPORTED_TYPESCRIPT_SYNTAX`.
- It **ignores `tsconfig.json`**, so `paths` and similar settings don't apply.
- Import specifiers need the real extension (`./file.ts`), and `.tsx` files are not supported.
- Types must be imported with the `type` keyword, or Node will treat the import as a value.
- Whether a `.ts` file is ESM or CommonJS follows the same rules as `.js`: the nearest `package.json` `type` field, or `.mts`/`.cts`.

The Node docs recommend a tsconfig that makes the compiler enforce those limits for you: `erasableSyntaxOnly`, `verbatimModuleSyntax`, `module: nodenext`, `target: esnext` and `rewriteRelativeImportExtensions`, plus `noEmit` if the code is only ever executed.[^nodets] `erasableSyntaxOnly` makes `tsc` report the unsupported syntax as an error.[^tsconfig]

Here is a complete Node-ready config. The `package.json` needs `"type": "module"` too, or `verbatimModuleSyntax` rejects `import` statements as CommonJS.

```json
{
  "compilerOptions": {
    "module": "nodenext",
    "target": "esnext",
    "noEmit": true,
    "erasableSyntaxOnly": true,
    "verbatimModuleSyntax": true,
    "rewriteRelativeImportExtensions": true,
    "types": ["node"],
    "noUncheckedIndexedAccess": true
  }
}
```

An `enum` in such a project stops `tsc` with `TS1294: This syntax is not allowed when 'erasableSyntaxOnly' is enabled`, and Node itself fails with `TypeScript enum is not supported in strip-only mode`. A constant object plus a derived union type does the same job with nothing but erasable syntax:

<!-- check: run -->
```ts
const Color = { Red: "red", Green: "green" } as const;
type Color = (typeof Color)[keyof typeof Color];

function paint(color: Color): string {
  return `painting it ${color}`;
}

console.log(paint(Color.Green));
console.log(Object.values(Color));
```

<!-- check: output -->
```text
painting it green
[ 'red', 'green' ]
```

## When to build instead

Type stripping suits scripts, tools and servers that run on a known Node version. Libraries published to other people, and code that needs `paths`, decorators or enums, still go through a build (a bundler, `tsc` with emit, or a loader such as `tsx`, which the Node docs name as the route to full TypeScript support).[^nodets] A browser app always goes through a bundler. See [modules, bundlers and build tools](../../web/modules_bundlers_and_build_tools.md).

## Perspectives

There are two ways to run TypeScript on Node, and the Node documentation presents both. Type stripping is lightweight: no build step, no source maps, but only erasable syntax and no tsconfig. A third-party loader such as `tsx` gives full TypeScript support, including `tsconfig.json`.[^nodets] The first is simpler to operate and the second removes the syntax restrictions. The choice follows from whether the code needs enums, `paths` or decorators.

## References

[^ts7]: Daniel Rosenwasser, *Announcing TypeScript 7.0*, TypeScript blog, Microsoft, 2026. https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/ (accessed 2026-12-11).
[^nodereleases]: OpenJS Foundation, *Node.js Releases*. https://nodejs.org/en/about/previous-releases (accessed 2026-12-11).
[^tsconfig]: Microsoft, *TSConfig Reference*. https://www.typescriptlang.org/tsconfig/ (accessed 2026-12-11).
[^nodets]: OpenJS Foundation, *Node.js Documentation: Modules: TypeScript*, v26.15.0. https://nodejs.org/api/typescript.html (accessed 2026-12-11).
