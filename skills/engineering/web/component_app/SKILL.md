---
name: component_app
description: >
  Start or extend a component-based front end (React with TypeScript on
  Vite, or a React framework): project choice, component and state rules,
  forms, data fetching and checks. Use when creating a React app or adding
  features to one, or when migrating off Create React App.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/web/react_and_component_frameworks.md
  - ../../../../wiki/engineering/web/state_forms_and_data_fetching.md
  - ../../../../wiki/engineering/web/modules_bundlers_and_build_tools.md
  - ../../../../wiki/engineering/web/rendering_strategies.md
  - ../../../../wiki/engineering/languages/typescript/type_system.md
external: []
---

# Component App

**Use this when:** a React (or similar) app is created, extended or migrated. Scope: React 19. An existing project's framework and conventions win; the other component frameworks follow the same habits.

## Rules
- **Choose by need:** routing, server rendering and data loading wanted together → a framework (Next.js or React Router). A client-only app or widget → Vite with the React and TypeScript template. A content site with a few widgets → static HTML with islands (see rendering_strategies).
- **Never Create React App** for new work: deprecated since February 2025. An existing `react-scripts` app is migrated to Vite or a framework as its own change.
- **Function components and hooks only.** No class components in new code.
- **Components are pure:** same props and state give the same output; no mutation of outside variables during render.
- **Hooks at the top level only:** never in loops, conditions, nested functions or after an early return.
- **Store the minimum state;** derive the rest during render. Related fields that change together are one object; mutually exclusive flags become one `status`.
- **No `useEffect` to transform data or to respond to a click.** Effects only synchronise with outside systems; every effect with a subscription or request returns a cleanup.
- **Lists:** `key` is a stable id from the data, never the index for reorderable lists, never `Math.random()`.
- **State updates from old state** use the updater form: `setX((x) => ...)`. Never mutate state.
- **Fetching:** check `response.ok`, pass an `AbortSignal`, validate the body (see types_that_help), and show loading, error and empty states. More than a couple of fetches → TanStack Query or the framework's loader.
- **Forms:** real `form`, `label` and native validation attributes; read values with `FormData`; revalidate on the server.
- **Env vars:** every `VITE_*` value is public. No secrets in them.
- **Update React and the framework promptly:** a critical remote-code-execution flaw in Server Components was fixed in 19.0.1, 19.1.2 and 19.2.1.
- **Accessibility** per the accessible_interface skill.

## Steps
1. Scaffold: `npm create vite@latest`, choose React and TypeScript; then follow the TypeScript project_setup skill for `tsconfig` and scripts.
2. GitHub Pages under a repository path: set `base: "/<repo>/"` in `vite.config`, build in CI, deploy `dist`.
3. Build features as small pure components; lift state to the nearest common parent only when two components need it.
4. Check: `npm run typecheck`, `npm test`, `npm run build`, and keyboard-only use of the new screen.
5. Before finishing, run the app and use the feature, including the error path.

## Decisions
- If state is shared by distant components → context for rarely changing values; a store or a data library for the rest.
- If the app needs SEO or fast first paint on content → server or static rendering, not a client-only app.
- If the React Compiler is enabled → remove hand-written `useMemo`/`useCallback` only where profiling shows they are not needed.
- If unsure → grill the maintainer.
