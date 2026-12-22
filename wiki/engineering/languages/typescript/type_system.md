---
title: The TypeScript Type System
summary: How TypeScript checks types by shape, what disappears at runtime, how narrowing and unions work, and the handful of type tools worth knowing.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/typescript/types_that_help/SKILL.md
  - ../../../../skills/engineering/web/component_app/SKILL.md
  - ../../../../skills/engineering/languages/typescript/project_setup/SKILL.md
external: []
last_verified: 2026-12-11
---

# The TypeScript Type System

> **In short:** TypeScript checks the *shape* of values, not their names, and every type is erased before the program runs. So a type is a claim the compiler checks against your code, never a check on data that arrives later. Model states as unions with a shared tag, narrow them with ordinary JavaScript tests, and let the compiler prove you handled every case.

TypeScript 7.0 shipped in June 2026 as a native port of the compiler, and 7.1 is in release-candidate as of December 2026.[^ts7][^ts71] The type system described here is the same one across those versions: the 7.0 announcement says it is meant to match 6.0's type-checking behaviour.[^ts7]

## Shape, not name

TypeScript is structurally typed: it asks whether a value has the properties a type requires, and ignores what the value was called or where it was declared.[^everyday] A function that takes `{ x: number; y: number }` accepts any object with those two properties.

Two things follow. A class instance and a plain object literal are interchangeable if their shapes match. And two unrelated types that happen to have the same shape can be passed for each other, which is sometimes a bug you have to guard against with a tag field.

## Types are erased

Type annotations and type assertions are removed by the compiler and do not affect what the program does when it runs.[^everyday] That has one large consequence: `value as User` checks nothing. It tells the compiler to believe you. For data from the network, a file or `JSON.parse`, the type system has no way to know the real shape, and [validating data at runtime](validating_data_at_runtime.md) is the answer.

It also means TypeScript features that need generated JavaScript (enums, parameter properties, runtime namespaces) are a different kind of thing from types. [tsconfig and Node](tsconfig_and_node.md) covers why that matters when Node runs `.ts` files directly.

## `any`, `unknown` and `never`

| Type | Meaning | Use |
|---|---|---|
| `any` | Switches checking off for that value | Avoid; it gives up the checking the project is paying for |
| `unknown` | Could be anything, and must be narrowed before use | The type for data you have not checked yet |
| `never` | No value exists | The result of narrowing everything away |

`unknown` is the type-safe counterpart of `any`.[^ts30] `never` is assignable to every type, but nothing except `never` is assignable to it, and that asymmetry is what makes exhaustiveness checking work.[^narrowing]

## Unions and narrowing

A union type says "one of these". TypeScript follows JavaScript's own control flow (`typeof` checks, `in`, equality, truthiness, `instanceof`) and narrows the union inside each branch.[^narrowing]

A **discriminated union** is a union whose members all share a property with a literal type. Checking that property narrows the whole object.[^narrowing] Add a `default` branch that assigns the value to `never`, and the compiler reports an error the day someone adds a new member that you forgot to handle.[^narrowing]

<!-- check: run -->
```ts
type Shape =
  | { kind: "circle"; radius: number }
  | { kind: "square"; side: number }
  | { kind: "triangle"; base: number; height: number };

function area(shape: Shape): number {
  switch (shape.kind) {
    case "circle":
      return Math.PI * shape.radius ** 2;
    case "square":
      return shape.side ** 2;
    case "triangle":
      return (shape.base * shape.height) / 2;
    default: {
      const unreachable: never = shape;
      return unreachable;
    }
  }
}

console.log(area({ kind: "square", side: 3 }));
```

<!-- check: output -->
```text
9
```

Remove the `triangle` case from this function, or add a fourth shape without a case, and the `never` line stops compiling:

<!-- check: fails -->
```ts
type Shape =
  | { kind: "circle"; radius: number }
  | { kind: "square"; side: number }
  | { kind: "hexagon"; side: number };

function area(shape: Shape): number {
  switch (shape.kind) {
    case "circle":
      return Math.PI * shape.radius ** 2;
    case "square":
      return shape.side ** 2;
    default: {
      const unreachable: never = shape;
      return unreachable;
    }
  }
}
```

When no built-in test fits, write a **type predicate**: a function whose return type is `value is Something`.[^narrowing] The compiler trusts it, so the body of the function is the only thing keeping it honest.

## Interfaces and type aliases

For object shapes the two are close to interchangeable. The handbook's own advice is to use `interface` until you need a feature that only `type` has.[^everyday] The handbook's page lists where the two differ.

## Building types from types

TypeScript can derive types instead of repeating them, which keeps one source of truth:[^typesfrom]

- `keyof T` and `typeof value` turn a type or a value into a type.
- Indexed access (`T["a"]`) picks out one property's type.
- Generics take type parameters, and `extends` constrains what they accept.[^generics]
- Mapped and conditional types transform one type into another.[^mapped]
- Utility types cover the common transformations: `Partial<T>` makes every property optional, `Pick<T, K>` keeps some, `Omit<T, K>` drops some, `Readonly<T>`, `Record<K, T>` and `ReturnType<F>` do what their names say.[^utility]

## `satisfies`

Annotating a variable with a type widens it to that type and loses detail. The `satisfies` operator, added in TypeScript 4.9, checks that an expression matches a type without changing the type the expression has.[^ts49]

<!-- check: run -->
```ts
const palette = {
  red: [255, 0, 0],
  green: "#00ff00",
} satisfies Record<string, string | number[]>;

console.log(palette.green.toUpperCase());
console.log(palette.red.map((c) => c / 255));

type User = { id: number; name: string; email: string };
type UserPatch = Partial<Omit<User, "id">>;
const patch: UserPatch = { name: "Ada" };
console.log(patch);
```

<!-- check: output -->
```text
#00FF00
[ 1, 0, 0 ]
{ name: 'Ada' }
```

Here `palette.green` is still known to be a string and `palette.red` an array, which an annotation of `Record<string, string | number[]>` would have hidden. The typo `palette.blue` would not compile.

## Traps that bite

- **Assertions are not checks.** Prefer narrowing or validation; reserve `as` for cases like `getElementById` where you know something the compiler can't.[^everyday]
- **Optional properties and indexed access.** Reading `obj[key]` from an index signature gives the declared type even though the key may be missing, until `noUncheckedIndexedAccess` is on. See [tsconfig and Node](tsconfig_and_node.md).[^tsconfig]
- **Shape equality hides intent.** If an `OrderId` and a `UserId` are both `string`, they are interchangeable. Add a tag property when mixing them up would be costly.
- **Object literals get an extra check.** TypeScript reports properties the target type does not declare, which catches typos such as `colour` for `color`; it does not make the type exact.[^objects]

## Further reading

- Microsoft, [*The TypeScript Handbook*](https://www.typescriptlang.org/docs/handbook/intro.html): the "Narrowing" and "Everyday Types" chapters are the best next read.

## References

[^ts7]: Daniel Rosenwasser, *Announcing TypeScript 7.0*, TypeScript blog, Microsoft, 2026. https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/ (accessed 2026-12-11).
[^ts71]: Daniel Rosenwasser, *Announcing TypeScript 7.1 RC*, TypeScript blog, Microsoft, 2026. https://devblogs.microsoft.com/typescript/ (accessed 2026-12-11).
[^everyday]: Microsoft, *TypeScript Documentation: Everyday Types*. https://www.typescriptlang.org/docs/handbook/2/everyday-types.html (accessed 2026-12-11).
[^ts30]: Microsoft, *TypeScript Documentation: TypeScript 3.0*. https://www.typescriptlang.org/docs/handbook/release-notes/typescript-3-0.html (accessed 2026-12-11).
[^narrowing]: Microsoft, *TypeScript Documentation: Narrowing*. https://www.typescriptlang.org/docs/handbook/2/narrowing.html (accessed 2026-12-11).
[^typesfrom]: Microsoft, *TypeScript Documentation: Creating Types from Types*. https://www.typescriptlang.org/docs/handbook/2/types-from-types.html (accessed 2026-12-11).
[^generics]: Microsoft, *TypeScript Documentation: Generics*. https://www.typescriptlang.org/docs/handbook/2/generics.html (accessed 2026-12-11).
[^mapped]: Microsoft, *TypeScript Documentation: Mapped Types*. https://www.typescriptlang.org/docs/handbook/2/mapped-types.html (accessed 2026-12-11).
[^utility]: Microsoft, *TypeScript Documentation: Utility Types*. https://www.typescriptlang.org/docs/handbook/utility-types.html (accessed 2026-12-11).
[^ts49]: Microsoft, *TypeScript Documentation: TypeScript 4.9*, The satisfies Operator. https://www.typescriptlang.org/docs/handbook/release-notes/typescript-4-9.html (accessed 2026-12-11).
[^tsconfig]: Microsoft, *TSConfig Reference*, noUncheckedIndexedAccess. https://www.typescriptlang.org/tsconfig/ (accessed 2026-12-11).
[^objects]: Microsoft, *TypeScript Documentation: Object Types*, Excess Property Checks. https://www.typescriptlang.org/docs/handbook/2/objects.html (accessed 2026-12-11).
