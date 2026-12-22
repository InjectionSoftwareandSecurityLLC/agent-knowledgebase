---
name: partial_test_data
description: >
  Give TypeScript tests only the data they care about without casting. Use
  when tests build huge objects for one field, or are full of `as` and
  `as unknown as` casts.
sensitivity: public
wiki: []
external: []
---

# Partial Test Data in TypeScript

**Use this when:** a test needs one field of a large type. **Test code only,** never in code that ships.

## Rules
- Use `@total-typescript/shoehorn` instead of casts:

| Instead of | Use | For |
|---|---|---|
| `{…} as Request` | `fromPartial({…})` | Some fields, still type-checked |
| `{…} as unknown as Request` | `fromAny({…})` | Wrong data on purpose, to test errors |
| a full object, checked | `fromExact({…})` | Every field required |

```ts
import { fromPartial } from "@total-typescript/shoehorn";
getUser(fromPartial({ body: { id: "123" } }));
```

## Steps
1. Find the casts: `grep -rnE " as (unknown|[A-Z])" --include='*.test.ts' --include='*.spec.ts' .`
2. Ask whether the function needs the whole object at all. Passing only what it uses is the better fix ([module_design](../../../practices/module_design/SKILL.md)).
3. For the rest: `npm i -D @total-typescript/shoehorn`, replace the casts a file at a time, then run the type check and the tests.

## Decisions
- If only a test or two need it → a small helper that builds the object is enough, with no new package.
- If unsure → grill the maintainer.
