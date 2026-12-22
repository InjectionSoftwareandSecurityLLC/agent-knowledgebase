---
name: vanilla_js_app
description: >
  Build interactive pages with plain HTML, CSS and ES modules and no
  framework: script loading, DOM updates, events, fetch, storage and
  progressive enhancement. Use for static sites, small tools and widgets
  that don't justify a build step.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/web/javascript_language_essentials.md
  - ../../../../wiki/engineering/web/event_loop_and_async_javascript.md
  - ../../../../wiki/engineering/web/modules_bundlers_and_build_tools.md
  - ../../../../wiki/engineering/web/browser_storage_and_offline.md
  - ../../../../wiki/engineering/web/state_forms_and_data_fetching.md
external: []
---

# Vanilla JS App

**Use this when:** a page or small tool is built without a framework, typically a static site on GitHub Pages. Scope: browser code. Existing scripts in a project keep their style unless asked to change.

## Rules
- **The page works without JavaScript first** (content and links in HTML); script enhances it.
- **Load scripts as modules:** `<script type="module" src="...">`, which defers by default, is strict, and has its own scope. No inline handlers (`onclick=`), no new globals.
- **`const` by default, `let` when reassigned, never `var`.** `===` always. `??` for defaults, not `||`.
- **Events:** `addEventListener`, never `onload =` or `onclick =` properties (they overwrite). Delegate from a parent for lists. Scroll, wheel and touch listeners get `{ passive: true }`.
- **Wait for the DOM only if the script is not a module** (`DOMContentLoaded`); module scripts already run after parsing.
- **Text goes in with `textContent`.** Never put fetched or user-supplied text into `innerHTML`.
- **Fetch:** check `response.ok`, handle rejections, pass `{ signal }` from an `AbortController`, and validate the JSON before use.
- **No secret in client code.** An API key in a script is public; restrict it at the provider by origin and scope, or call it through a function you control (see limits_of_client_side_secrets).
- **Storage:** `localStorage` only for small preferences; wrap in `try`/`catch`, version the record, tolerate missing or corrupt data. Never store tokens or sessions there.
- **Timing:** no `setTimeout` guesses for readiness; use events, promises or `IntersectionObserver`.
- **Forms:** native `form`, `label` and validation attributes; `FormData` to read; `fetch` to send; revalidate on the server.
- **Dialogs, menus, tabs:** use `dialog`, `details` and real buttons before writing widgets (see accessible_interface).
- **Caching:** version asset URLs when files change (see cache_busting_strategies).

## Steps
1. Write the HTML for the no-script experience.
2. Add `main.js` as a module; import small modules from it.
3. Select elements once, attach listeners, and update the DOM through small functions.
4. Run locally through a server (`python3 -m http.server`), not from `file://`.
5. Check the console is clean; Tab through the page; try it with the network throttled and with an error response.
6. Hosting: follow the github_pages_hosting skill.

## Decisions
- If the page needs npm packages, TypeScript or JSX → add Vite (see component_app and the TypeScript project_setup skills).
- If state spans many interacting parts → consider a small framework before hand-rolling one.
- If data is third-party and changes slowly → bake it at build time (see baked_data_pipeline).
- If unsure → grill the maintainer.
