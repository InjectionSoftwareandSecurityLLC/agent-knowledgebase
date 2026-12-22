---
name: types_that_help
description: >
  Write TypeScript types that catch real bugs: unions with a tag, exhaustive
  switches, unknown at boundaries, validation of outside data, and derived
  types. Use when writing or reviewing TypeScript, or when a type has `any`,
  `as` or duplicated shapes.
sensitivity: public
wiki:
  - ../../../../../wiki/engineering/languages/typescript/type_system.md
  - ../../../../../wiki/engineering/languages/typescript/validating_data_at_runtime.md
  - ../../../../../wiki/engineering/languages/typescript/tsconfig_and_node.md
external: []
---

# Types That Help

**Use this when:** TypeScript is written or reviewed. Scope: universal. An existing project's conventions win.

## Rules
- **No `any`.** Use `unknown` for values not yet checked, and narrow before use.
- **`as` is not a check.** Allowed only where you know something the compiler can't (for example `getElementById` returning a specific element). Never `as` on data from `fetch`, `JSON.parse`, storage or a form.
- **Outside data is validated once, at the edge,** by a schema (Zod or another Standard Schema library) or a small parse function returning `{ ok: true, value } | { ok: false, error }`. Inner code takes only the parsed type.
- **Model states as a union with a literal tag** (`kind`, `status`), not a bag of optional fields.
- **Every `switch` over a union ends with a `default` that assigns the value to `never`.**
- **Use `satisfies`** to check a config or lookup object against a type while keeping its precise type.
- **Derive instead of repeating:** `typeof`, `keyof`, indexed access, and `Partial`, `Pick`, `Omit`, `Readonly`, `Record`, `ReturnType`.
- **`interface` for object shapes** until a `type` alias is needed (for example for a union).
- **No `enum`** in code Node runs directly or that is erasable-only: use `as const` object plus `(typeof X)[keyof typeof X]`.
- **Type predicates (`value is T`) must really check.** Their body is the only thing keeping them honest.
- **Turn on `noUncheckedIndexedAccess`;** then handle the `undefined` from array and record reads.
- **Tag types that must not be mixed** (`UserId` vs `OrderId`) when mixing them would cost something; plain `string` aliases are interchangeable.

## Steps
1. Find the boundaries: network, storage, files, env, user input. Type each as `unknown` and add a parser.
2. Replace flags and optional-field combinations with a tagged union.
3. Add the `never` default to each switch; remove one case to confirm it fails to compile, then restore it.
4. Run `tsc --noEmit` with no new errors and no new `any` or `as`.

## Decisions
- If a schema library is too heavy for a small page → write the parse function by hand for a few fields.
- If a library returns `any` → assign it to `unknown` or a validated type at once.
- If a type is getting long and clever → split it, or drop it; simple types beat precise unreadable ones.
- If unsure → grill the maintainer.
