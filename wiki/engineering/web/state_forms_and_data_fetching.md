---
title: State, Forms and Data Fetching
summary: Where each kind of state should live, how forms and their validation work in the browser, and how to fetch data without races, stale screens or silent failures.
sensitivity: public
skills:
  - ../../../skills/engineering/web/component_app/SKILL.md
  - ../../../skills/engineering/web/vanilla_js_app/SKILL.md
external: []
last_verified: 2026-12-11
---

# State, Forms and Data Fetching

> **In short:** Keep each piece of state in the lowest place that works: a variable, a component, a shared parent, the URL, or a server cache. Treat data that lives on a server as a cache with an age, not as local state. Let the browser's form features do the basic validation, always validate again on the server, and never assume a `fetch` succeeded just because it resolved.

## Kinds of state

Different state has different homes. Mixing them is the usual source of bugs.

| Kind | Example | Where it lives |
|---|---|---|
| Local UI state | Is this menu open, what is typed in the box | One component |
| Shared UI state | The selected tab that two panels depend on | The closest common parent |
| App-wide client state | Theme, signed-in user | Context or a small store |
| Location state | Page, filters, selected item | The URL, so it can be linked and survives reload |
| Server state | A product list, a profile | A cache that knows when it is stale |

In React, state shared by two components moves up to their closest common parent and flows back down as props, which the docs call lifting state up.[^lift] When that means passing props through many layers, context can supply a value to a whole subtree.[^context] For a store that lives outside React, `useSyncExternalStore` subscribes a component to it.[^sync]

Two habits matter more than the choice of tool. First, store the minimum and derive the rest, as covered in [React and component frameworks](react_and_component_frameworks.md). Second, put anything the user might want to link to, bookmark or reload into the URL, not into memory.

## Server state is a cache

Data fetched from a server is a copy owned elsewhere. It can go stale, be fetched twice, fail, or race with a newer request. Libraries built for this treat it as a cache. TanStack Query describes its job as fetching, caching, synchronising and updating server state.[^tqoverview] By default it considers cached data stale immediately, keeps unused data for five minutes before collecting it, and retries a failed query three times with exponential backoff before showing an error. `staleTime` controls how long data counts as fresh.[^tqdefaults]

You don't need a library for a page with one fetch. You do need one once several components want the same data, or you find yourself writing loading flags, retries and invalidation by hand. A framework's own data loading (React Router, Next.js) can fill the same role.

## Fetching safely

The rules from [the event loop article](event_loop_and_async_javascript.md) apply:

- Check `response.ok`: `fetch` resolves on HTTP errors.[^fetch]
- Cancel or ignore stale requests with an `AbortController`.
- Validate the response body before using it. See [validating data at runtime](../languages/typescript/validating_data_at_runtime.md).
- Model the request as one status (`idle`, `loading`, `error`, `success`) rather than separate booleans, so impossible combinations can't exist.[^structure]

## Forms

A form is the platform's built-in way to collect input, and most of what you want already exists.

**Validation attributes.** `required`, `type="email"`, `min`, `max`, `pattern` and similar attributes make the browser check input and show messages before submission.[^formval] The Constraint Validation API (`validity`, `setCustomValidity()`, `reportValidity()`) lets script add custom rules.[^formval] Adding `novalidate` to the form turns off the browser's messages so you can display your own, though it doesn't disable the validation API itself.[^formval]

**Reading values.** `FormData` builds a set of key/value pairs from a form, ready to send with `fetch`.[^formdata] Run it without a browser to see its shape:

<!-- check: run -->
```js
// Turn a submitted form into a checked object, with no browser needed.
const form = new FormData();
form.set("email", "ada@example.com");
form.set("age", "36");
form.append("tag", "a");
form.append("tag", "b");

const raw = Object.fromEntries(form);
console.log(raw);
console.log(form.getAll("tag"));

function parseSignup(data) {
  const errors = {};
  const email = String(data.get("email") ?? "").trim();
  if (!/^[^@\s]+@[^@\s]+$/.test(email)) errors.email = "enter an email address";
  const age = Number(data.get("age"));
  if (!Number.isInteger(age) || age < 0) errors.age = "enter a whole number";
  return Object.keys(errors).length ? { ok: false, errors } : { ok: true, value: { email, age } };
}
console.log(parseSignup(form));

const bad = new FormData();
bad.set("email", "nope");
bad.set("age", "x");
console.log(parseSignup(bad));
```

<!-- check: output -->
```text
{ email: 'ada@example.com', age: '36', tag: 'b' }
[ 'a', 'b' ]
{ ok: true, value: { email: 'ada@example.com', age: 36 } }
{
  ok: false,
  errors: { email: 'enter an email address', age: 'enter a whole number' }
}
```

Two things to notice. Every value arrives as a string, so numbers need converting and checking. And `Object.fromEntries` kept only the last `tag`: a field with several values needs `getAll`.

**Always validate on the server too.** Client-side validation is for the person typing. MDN's warning is that you should never trust data a client sends, because a malicious user can alter the network request even when the form validated correctly.[^formval]

**Controlled and uncontrolled inputs.** In React, a controlled input takes its value from state and updates it on every change. An uncontrolled one keeps its own value, and you read it on submit with `FormData`. Prefer uncontrolled inputs with native validation for simple forms, since there is nothing to keep in sync, and use controlled ones when the UI must react to each keystroke.

**React 19 actions.** React 19 lets a form's `action` prop take a function. The form then resets after submission, and `useActionState` tracks the result and a pending flag; `useOptimistic` shows the expected result while the request is in flight.[^r19][^actionstate]

**Accessibility.** Every field needs a `<label>`, and error messages need to be tied to their field and announced. See [HTML semantics and accessibility](html_semantics_and_accessibility.md).

## Traps that bite

- **Storing server data in local state and never refreshing it.** It is a cache; give it a lifetime.
- **Separate `isLoading` and `isError` flags** that can both be true.[^structure]
- **Fetching in an effect with no cleanup**, so a slow earlier response overwrites a newer one.[^noeffect]
- **Trusting form values as numbers.** They are strings.
- **Client-only validation.**[^formval]
- **Losing form input on error.** Re-render with what the user typed, and put focus on the first error.

## References

[^lift]: Meta Open Source, *Sharing State Between Components*, React documentation. https://react.dev/learn/sharing-state-between-components (accessed 2026-12-11).
[^context]: Meta Open Source, *Passing Data Deeply with Context*, React documentation. https://react.dev/learn/passing-data-deeply-with-context (accessed 2026-12-11).
[^sync]: Meta Open Source, *useSyncExternalStore*, React reference. https://react.dev/reference/react/useSyncExternalStore (accessed 2026-12-11).
[^tqoverview]: TanStack contributors, *Overview*, TanStack Query documentation. https://tanstack.com/query/latest/docs/framework/react/overview (accessed 2026-12-11).
[^tqdefaults]: TanStack contributors, *Important Defaults*, TanStack Query documentation. https://tanstack.com/query/latest/docs/framework/react/guides/important-defaults (accessed 2026-12-11).
[^fetch]: Mozilla contributors, *Window: fetch() method*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/API/Window/fetch (accessed 2026-12-11).
[^structure]: Meta Open Source, *Choosing the State Structure*, React documentation. https://react.dev/learn/choosing-the-state-structure (accessed 2026-12-11).
[^formval]: Mozilla contributors, *Client-side form validation*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Learn_web_development/Extensions/Forms/Form_validation (accessed 2026-12-11).
[^formdata]: Mozilla contributors, *FormData*, MDN Web Docs. https://developer.mozilla.org/en-US/docs/Web/API/FormData (accessed 2026-12-11).
[^r19]: Meta Open Source, *React v19*, React blog, 2024. https://react.dev/blog/2024/12/05/react-19 (accessed 2026-12-11).
[^actionstate]: Meta Open Source, *useActionState*, React reference. https://react.dev/reference/react/useActionState (accessed 2026-12-11).
[^noeffect]: Meta Open Source, *You Might Not Need an Effect*, React documentation. https://react.dev/learn/you-might-not-need-an-effect (accessed 2026-12-11).
