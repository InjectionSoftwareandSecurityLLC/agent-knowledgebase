---
title: Validating Data at Runtime in TypeScript
summary: Why types can't vouch for data that arrives from outside, how to check it by hand or with a schema library, and where to put the check.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/typescript/types_that_help/SKILL.md
external: []
last_verified: 2026-12-11
---

# Validating Data at Runtime in TypeScript

> **In short:** TypeScript's types are erased before the program runs, so they say nothing about a response body, a form, a file or a message. Treat everything from outside as `unknown`, check its shape once at the edge of the program, and let the type of the result carry the proof inwards. A schema library writes the check and the type from one definition.

## The gap

A type annotation is removed by the compiler and has no effect when the code runs.[^everyday] So when a function says it returns a `Player`, nothing verifies that the JSON behind it really holds a string `username` and a numeric `xp`. `JSON.parse` returns whatever the text describes (an object, array, string, number, boolean or null), and throws a `SyntaxError` only if the text isn't JSON at all.[^jsonparse]

The result of a cast is the same lie in a different place. `await response.json() as Player` compiles, runs, and fails later, somewhere unrelated, when a field turns out to be missing. The [type system article](type_system.md) explains why assertions check nothing.

The places this applies are every boundary where the program doesn't control the data: HTTP responses, request bodies, `localStorage`, query strings, `postMessage`, files, environment variables and anything a user types.

## Parse, don't just check

The useful habit is to convert untrusted data into a trusted type in one place. Start from `unknown`, which is the type-safe counterpart of `any` and has to be narrowed before it can be used.[^ts30] Return either the typed value or an error, and let the rest of the program take only the typed value. After that point nobody re-checks.

<!-- check: run -->
```ts
type Player = { username: string; xp: number };

type Result<T> = { ok: true; value: T } | { ok: false; error: string };

function parsePlayer(input: unknown): Result<Player> {
  if (typeof input !== "object" || input === null) {
    return { ok: false, error: "expected an object" };
  }
  const { username, xp } = input as Record<string, unknown>;
  if (typeof username !== "string") {
    return { ok: false, error: "username must be a string" };
  }
  if (typeof xp !== "number" || !Number.isFinite(xp)) {
    return { ok: false, error: "xp must be a finite number" };
  }
  return { ok: true, value: { username, xp } };
}

const body = JSON.parse('{"username":"billie","xp":"100"}');
const result = parsePlayer(body);
if (result.ok) {
  console.log(result.value.xp + 1);
} else {
  console.log(result.error);
}
console.log(parsePlayer({ username: "ada", xp: 7 }));
```

<!-- check: output -->
```text
xp must be a finite number
{ ok: true, value: { username: 'ada', xp: 7 } }
```

The one `as` in the function is a narrowing step on a value already known to be a non-null object, and every field is then checked before it is used. That is acceptable. The cast in the previous section is not, because nothing follows it.

Writing this by hand is fine for two or three fields. It stops being fine when shapes nest, when there are twenty of them, or when the type and the check drift apart because someone edited one.

## Schema libraries

A schema library lets you describe the shape once. It validates against it at runtime and derives the TypeScript type from the same description, so the two cannot disagree. Zod is one such library; its documentation describes it as a TypeScript-first validation library with static type inference.[^zod] Its `parse` returns a deep clone of valid input, strongly typed, and throws a `ZodError` when validation fails. `safeParse` returns a result object instead, so no `try`/`catch` is needed.[^zodbasics]

This sample was checked with Zod 4.6 (the current line in December 2026):[^zod]

<!-- check: skip: needs the zod package from npm; verified separately with zod 4.6.7 -->
```ts
import * as z from "zod";

const Player = z.object({
  username: z.string(),
  xp: z.number(),
});
type Player = z.infer<typeof Player>;

const result = Player.safeParse(JSON.parse('{"username":"billie","xp":"100"}'));
if (!result.success) {
  console.log(result.error.issues.map((i) => `${i.path.join(".")}: ${i.message}`));
} else {
  const player: Player = result.data;
  console.log(player.xp + 1);
}
```

```text
[ 'xp: Invalid input: expected number, received string' ]
```

Three behaviours in such libraries cause surprises, and Zod documents each:

- **Unknown keys are dropped.** By default, properties the schema doesn't mention are stripped from the parsed result.[^zodapi] That is usually what you want at an API boundary, and it is a trap if you expected the object back unchanged.
- **Coercion is opt-in.** `z.coerce.number()` applies `Number(input)` first, which is how you accept `"42"` from a form field. Without it a string is an error.[^zodapi]
- **The input type and the output type can differ.** A coercing schema's input type is `unknown`, so `z.input` gives the input type and `z.infer` the output type.[^zodapi]

## Standard Schema

Libraries differ in style, and a tool that accepts a schema would otherwise need an adapter for each. Standard Schema is a set of shared TypeScript interfaces that a library can implement; its stated goal is that tools accept a single input with no library-specific adapters.[^stdschema] If you write a function that takes a schema, consider accepting that interface rather than one library's type.

## Where to validate

| Boundary | What to check |
|---|---|
| Server: request body, query, headers | Always. A client can send anything, whatever the browser form allowed.[^formval] |
| Browser: response from your own API | Worth it when client and server deploy separately, since the types can fall out of step |
| Browser: third-party API | Yes, and expect the shape to change without notice |
| `localStorage`, files, URL | Yes: the user, an older version of your app, or an extension may have changed it |
| Values already produced by your own typed code | No. That is what the types are for |

Browser-side validation of a form is a convenience for the person typing. MDN states the rule plainly: never trust data a client sends to your server, because a malicious user can alter the network request even if the form validated correctly.[^formval] See [state, forms and data fetching](../../web/state_forms_and_data_fetching.md) for the browser half.

## Cost and trade-offs

A schema library is a dependency that ships to the browser if you validate there. Zod advertises a 2 kb gzipped core bundle, and it also publishes a separate Zod Mini package.[^zod] For a handful of fields on a static site, the hand-written parser above is smaller and has no dependency to keep patched.

## References

[^everyday]: Microsoft, *TypeScript Documentation: Everyday Types*, Type Assertions. https://www.typescriptlang.org/docs/handbook/2/everyday-types.html (accessed 2026-12-11).
[^jsonparse]: Mozilla contributors, *JSON.parse()*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/JSON/parse (accessed 2026-12-11).
[^ts30]: Microsoft, *TypeScript Documentation: TypeScript 3.0*. https://www.typescriptlang.org/docs/handbook/release-notes/typescript-3-0.html (accessed 2026-12-11).
[^zod]: Zod project (@colinhacks), *Zod: Intro*. https://zod.dev/ (accessed 2026-12-11).
[^zodbasics]: Zod project (@colinhacks), *Zod: Basic usage*. https://zod.dev/basics (accessed 2026-12-11).
[^zodapi]: Zod project (@colinhacks), *Zod: Defining schemas*. https://zod.dev/api (accessed 2026-12-11).
[^stdschema]: Standard Schema project, *Standard Schema*. https://standardschema.dev/ (accessed 2026-12-11).
[^formval]: Mozilla contributors, *Client-side form validation*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Learn_web_development/Extensions/Forms/Form_validation (accessed 2026-12-11).
