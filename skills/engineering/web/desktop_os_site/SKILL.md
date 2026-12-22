---
name: desktop_os_site
description: >
  Build a website presented as a desktop operating system: draggable and
  resizable windows, a dock and start menu, an app registry, themes, a boot
  sequence, and a phone-style mobile mode. Use when designing or extending a
  "fake OS" site, portfolio, or game shell.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/web/dom_window_managers.md
external: []
---

# Desktop-OS-Style Site

**Use this when:** building or extending a static site whose interface is a desktop OS. Scope: static sites with no server ([github_pages_hosting](../github_pages_hosting/SKILL.md)).

## Rules
- **Stack, for static sites:** vanilla JS with no bundler; each script wrapped in its own self-invoking function; Bootstrap 4 + jQuery are acceptable; icons and fonts from CDNs (Font Awesome, Google Fonts) are fine; plain CSS driven by custom properties.
- **One app registry is the source of truth.** It's an array of `{ id, name, icon, url? }`. Desktop icons, dock, start menu and deep links are all *generated* from it. An entry with `url` opens a new tab instead of a window.
- **One window per app in the HTML.** Use the same id pattern and the same title bar markup for every app, e.g. `<section class="win" id="win-<id>" data-app="<id>">`. The title bar has close, minimize and maximize buttons; content goes in a body element.
- **The window manager owns window behaviour.** It handles opening, closing and maximizing; focus by incrementing a z-index counter; dragging by the title bar; resizing from the edges with minimum sizes; and cascading placement the first time a window opens.
- **Per-app "on open" hooks live in one place** (the `openApp` function), e.g. refresh a list, or focus an input.
- **Themes are an attribute on `<html>`** (`data-theme="<name>"`) that swaps CSS custom properties. Save the choice in localStorage and restore it on load.
- **Mobile is a mode, not a separate site.** Toggle a `body` class from a media-query check, re-checked on resize. In that mode, show a phone-style home screen of app icons with a short dock, open apps full screen, and give it a "home" control that closes the top app. Move shared elements between layouts rather than duplicating them.
- **Deep links:** `?app=<id>` opens that app on load, validated against the registry.
- **Modules share data only through a small frozen API on `window`.** No module reaches into another's internals.
- A boot sequence is optional theatre. Keep it short.

## Steps
1. HTML skeleton: boot overlay, desktop (top panel, start menu, icon area), windows container, dock, and a mobile home control.
2. CSS: put theme variables on `:root` with one override block per `html[data-theme=…]`. Style the window chrome once. Add `body.is-mobile` overrides.
3. JS core: the app registry, the window manager (open, close, focus, drag, resize), launchers built from the registry, the theme functions, mobile mode, deep links. Initialise everything in one `DOMContentLoaded` handler, in a fixed order.
4. Add each app: its window markup, a registry entry, and an open hook if needed. Put its logic in its own section, or its own file if it's large.
5. Expose a frozen API (`openApp`, `setTheme`, …) for other modules such as games.
6. Test with a local server and browser automation at desktop and phone widths ([github_pages_hosting](../github_pages_hosting/SKILL.md)).

## Decisions
- If an app shows live third-party data → [baked_data_pipeline](../baked_data_pipeline/SKILL.md).
- If an app plays audio → [audio_player](../audio_player/SKILL.md).
- If the OS hosts a terminal or game → [browser_terminal](../browser_terminal/SKILL.md) and [hacking_sim_game](../hacking_sim_game/SKILL.md).
- If one CSS file passes a couple of thousand lines → consider splitting it per app.
- If unsure → grill the maintainer.
