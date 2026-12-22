---
title: React and Component Frameworks
summary: What React asks of you (pure components, state as a snapshot, effects only for outside systems), how to start a project today, and where server components and the compiler fit.
sensitivity: public
skills:
  - ../../../skills/engineering/web/component_app/SKILL.md
external: []
last_verified: 2026-12-11
---

# React and Component Frameworks

> **In short:** A React component is a pure function from props and state to a description of the UI. State is a snapshot that changes only on the next render, derived values are calculated during render rather than stored, and effects exist to synchronise with systems outside React, not to move data between your own components. For new apps, React's own docs recommend a framework.

React 19.3 is the current release as of December 2026; it made View Transitions and Fragment Refs stable.[^r193] This page is about React, but the habits (small components, one source of truth, derived data) carry over to Vue, Svelte, Solid and the rest.

## Components are pure functions

React's rule is that rendering must be pure: a component takes the same inputs, props and state, and returns the same JSX, and it must not change objects or variables that existed before it rendered.[^pure] Side effects belong in event handlers or in effects. This is what lets React render a component more than once, or skip a render, without breaking your app.

Write components as functions. The React docs recommend function components over classes, and class components, though still supported, are not recommended in new code.[^class] Hooks (the `use...` functions) must be called at the top level of a component or another hook: not inside loops, conditions, nested functions or `try`/`catch`, and not after an early return.[^hooks]

## State is a snapshot

A local variable doesn't survive a re-render: React runs the component again from the top. `useState` provides the two things a variable can't: it retains data between renders and triggers a re-render when it changes.[^state] Setting state queues a render, it does not change the variable in the code that is already running. When the next value depends on the previous one, pass an updater function (`setCount(n => n + 1)`), which React queues and applies after the handler finishes.[^queue]

### Structure state well

The React docs give a short list for choosing state shape:[^structure]

- **Group** state that always changes together.
- **Avoid contradictions**: several flags that can disagree (`isLoading`, `isError`, `isDone`) are better as one `status` value.
- **Avoid redundant state**: if a value can be calculated from props or other state during render, don't store it.
- **Avoid duplication**, and avoid deeply nested state, which is awkward to update.

The sample below shows derived data: `visible` is calculated each render from `todos` and `onlyOpen`, so there is no extra state to keep in sync.

```tsx
import { useState } from "react";

type Todo = { id: string; text: string; done: boolean };

function TodoList({ todos, onToggle }: { todos: Todo[]; onToggle: (id: string) => void }) {
  return (
    <ul>
      {todos.map((todo) => (
        <li key={todo.id}>
          <label>
            <input type="checkbox" checked={todo.done} onChange={() => onToggle(todo.id)} />
            {todo.text}
          </label>
        </li>
      ))}
    </ul>
  );
}

export function App() {
  const [todos, setTodos] = useState<Todo[]>([
    { id: "a", text: "Write the page", done: false },
    { id: "b", text: "Ship it", done: false },
  ]);
  const [onlyOpen, setOnlyOpen] = useState(false);

  // Derived during render: no state, no effect
  const visible = onlyOpen ? todos.filter((t) => !t.done) : todos;

  function toggle(id: string) {
    setTodos((current) => current.map((t) => (t.id === id ? { ...t, done: !t.done } : t)));
  }

  return (
    <>
      <label>
        <input type="checkbox" checked={onlyOpen} onChange={(e) => setOnlyOpen(e.target.checked)} />
        Only open items
      </label>
      <TodoList todos={visible} onToggle={toggle} />
    </>
  );
}
```

This compiles under `tsc --strict` against React 19.3.1's types.

### Lists need stable keys

Give each list item a `key` that identifies the data, such as a database id. React falls back to the index if you give no key, but the order of items changes when they are inserted, deleted or reordered, and index keys then cause subtle bugs. Generating a key on the fly, for example with `Math.random()`, is no better.[^lists] State is attached to a position in the render tree, and a changed `key` makes React treat it as a different component, which is also the clean way to reset a component's state.[^preserve]

## Effects are for outside systems

An Effect (`useEffect`) runs code after rendering to synchronise a component with something outside React: a server connection, a non-React widget, analytics.[^effects] The React docs list two cases where you do not need one: transforming data for rendering (calculate it in the component instead), and handling user events (do it in the event handler, where you know what the user did).[^noeffect]

When an Effect does start a fetch, it needs a cleanup that ignores or cancels stale requests. Without it, typing quickly sends several requests and the response for an earlier query can arrive last and overwrite the right answer.[^noeffect] In development, Strict Mode deliberately mounts, unmounts and remounts a component to check that your cleanup works.[^effects]

```tsx
import { useEffect, useState } from "react";

export function Search({ query }: { query: string }) {
  const [results, setResults] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetch(`/api/search?q=${encodeURIComponent(query)}`, { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return response.json();
      })
      .then((data: unknown) => {
        if (!Array.isArray(data) || !data.every((item) => typeof item === "string")) {
          throw new Error("unexpected response shape");
        }
        setError(null);
        setResults(data);
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setError(err instanceof Error ? err.message : "failed");
      });
    return () => controller.abort(); // cleanup: ignore the stale request
  }, [query]);

  if (error) return <p role="alert">{error}</p>;
  return <ul>{results.map((r) => <li key={r}>{r}</li>)}</ul>;
}
```

Hand-written effects like this are what [data fetching libraries](state_forms_and_data_fetching.md) replace in larger apps.

## Starting a project

The React docs say to start a new app with a framework, and offer Next.js (App Router) and React Router v7 among the options, with a from-scratch build as the alternative if your needs don't fit one.[^create] Create React App was deprecated for new apps in February 2025, and the team points existing users to a framework or to Vite, Parcel or Rsbuild.[^cra] See [modules, bundlers and build tools](modules_bundlers_and_build_tools.md).

| Choose | When |
|---|---|
| A framework (Next.js, React Router) | Routing, data loading, server rendering and builds are all needed, and you want them integrated |
| Vite plus React | A client-only app or a widget, with your own choices for routing and data |
| No React | The page is mostly content with one small interactive part; plain JS or an islands tool is lighter. See [rendering strategies](rendering_strategies.md) |

## Server Components, actions and the compiler

**Server Components** render ahead of time, before bundling, in an environment separate from the client app. They can run once at build time, or per request on a server.[^rsc] They are not the same as server-side rendering. In December 2025 the React team disclosed an unauthenticated remote code execution vulnerability in React Server Components, fixed in versions 19.0.1, 19.1.2 and 19.2.1; apps whose React code does not use a server are not affected.[^rscsec] Keep the framework and React packages updated.

**Actions** in React 19 give a standard way to run a mutation and handle its pending, error and optimistic states, built around `<form action>`, `useActionState` and `useOptimistic`.[^r19]

**React Compiler** 1.0 is a build-time tool that adds automatic memoization, so you write fewer `useMemo` and `useCallback` calls by hand.[^compiler] It requires components to follow the rules above, which is another reason to keep them pure.

## Traps that bite

- **Mutating state.** `todos.push(x)` followed by `setTodos(todos)` changes nothing React can see. Create a new array.
- **Effects that sync state to state.** The effect runs after a render with stale data and forces a second render. Derive it instead.[^noeffect]
- **Copying props into state.** The copy goes stale when the prop changes.[^structure]
- **Index keys on reorderable lists.**[^lists]
- **Fetching in an effect with no cleanup.**[^noeffect]

## References

[^r193]: Meta Open Source, *React 19.3*, React blog, 2026. https://react.dev/blog/2026/09/09/react-19-3 (accessed 2026-12-11).
[^pure]: Meta Open Source, *Keeping Components Pure*, React documentation. https://react.dev/learn/keeping-components-pure (accessed 2026-12-11).
[^class]: Meta Open Source, *Component*, React reference. https://react.dev/reference/react/Component (accessed 2026-12-11).
[^hooks]: Meta Open Source, *Rules of Hooks*, React reference. https://react.dev/reference/rules/rules-of-hooks (accessed 2026-12-11).
[^state]: Meta Open Source, *State: A Component's Memory*, React documentation. https://react.dev/learn/state-a-components-memory (accessed 2026-12-11).
[^queue]: Meta Open Source, *Queueing a Series of State Updates*, React documentation. https://react.dev/learn/queueing-a-series-of-state-updates (accessed 2026-12-11).
[^structure]: Meta Open Source, *Choosing the State Structure*, React documentation. https://react.dev/learn/choosing-the-state-structure (accessed 2026-12-11).
[^lists]: Meta Open Source, *Rendering Lists*, React documentation. https://react.dev/learn/rendering-lists (accessed 2026-12-11).
[^preserve]: Meta Open Source, *Preserving and Resetting State*, React documentation. https://react.dev/learn/preserving-and-resetting-state (accessed 2026-12-11).
[^effects]: Meta Open Source, *Synchronizing with Effects*, React documentation. https://react.dev/learn/synchronizing-with-effects (accessed 2026-12-11).
[^noeffect]: Meta Open Source, *You Might Not Need an Effect*, React documentation. https://react.dev/learn/you-might-not-need-an-effect (accessed 2026-12-11).
[^create]: Meta Open Source, *Creating a React App*, React documentation. https://react.dev/learn/creating-a-react-app (accessed 2026-12-11).
[^cra]: Matt Carroll and Ricky Hanlon, *Sunsetting Create React App*, React blog, 2025. https://react.dev/blog/2025/02/14/sunsetting-create-react-app (accessed 2026-12-11).
[^rsc]: Meta Open Source, *Server Components*, React reference. https://react.dev/reference/rsc/server-components (accessed 2026-12-11).
[^rscsec]: Meta Open Source, *Critical Security Vulnerability in React Server Components*, React blog, 2025. https://react.dev/blog/2025/12/03/critical-security-vulnerability-in-react-server-components (accessed 2026-12-11).
[^r19]: Meta Open Source, *React v19*, React blog, 2024. https://react.dev/blog/2024/12/05/react-19 (accessed 2026-12-11).
[^compiler]: Meta Open Source, *React Compiler v1.0*, React blog, 2025. https://react.dev/blog/2025/10/07/react-compiler-1 (accessed 2026-12-11).
