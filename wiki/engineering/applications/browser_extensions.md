---
title: Browser Extensions
summary: "The WebExtensions model shared by Chrome, Firefox and Edge: a manifest, a background service worker, content scripts injected into pages, and the message passing between them — plus the permission model and the Manifest V3 service-worker lifecycle that trips people up."
sensitivity: public
skills: []
external: []
last_verified: 2026-12-11
---

# Browser Extensions

> **In short:** A browser extension is a small web app that runs inside the browser to extend it. Chrome, Edge and Firefox share the **WebExtensions** API, so one codebase largely targets all three. An extension is defined by a **manifest** (`manifest.json`) and is built from a few isolated pieces that talk by **message passing**: a **background script** (a *service worker* under Manifest V3) for central logic and events, **content scripts** injected into web pages to read and change their DOM, and optional UI (a toolbar **popup**, an **options** page). The two things that trip people up are the **permission model** (you declare what you can touch, users see it) and the **MV3 service-worker lifecycle** (your background script is not always running).

## The parts and how they communicate

MDN describes how an extension "adds features and functions to a browser" using the same web technologies as a web page.[^mdn] An extension is split into contexts that each see different things:

- **Background script / service worker:** the extension's hub — listens for browser events (tabs, alarms, messages), holds coordinating logic. Under **Manifest V3** it is a *service worker*, not a persistent page.
- **Content scripts:** JavaScript injected into matching web pages. They share the page's DOM but run in an **isolated world** — they can read and modify the page, but cannot see the page's JS variables, and the page can't see theirs.
- **UI surfaces:** a **popup** (toolbar button), an **options** page, and injected UI. These are ordinary extension pages.

These contexts don't share memory. A content script that needs to make a privileged call or store data **sends a message** to the background script, which does the work and replies. Message passing is the backbone of extension architecture — treat the content script as untrusted-ish and keep privileged work in the background.

## The manifest

`manifest.json` declares the extension: name, version, which scripts are background vs content, the pages/URLs content scripts match, the UI, and the **permissions** requested. It is the source of truth the browser reads; getting the `matches` patterns and permissions right is most of the setup.

## Permissions

Extensions are powerful — a content script on a banking page can read everything on it — so the model is **declared, visible, least-privilege**:

- Request only the permissions and host patterns you need; each one shows to the user at install and can scare them off.
- Prefer **activeTab** (access the current tab only when the user invokes the extension) and **optional permissions** (request at runtime when a feature is first used) over broad `<all_urls>` host access.
- Everything an extension can reach is a security surface; extension security specifics belong in the security domain, but the *design* rule is minimise what you ask for.

## The Manifest V3 lifecycle gotcha

Under MV3 the background service worker **is not persistent**: the browser starts it to handle an event and stops it when idle. Consequences:

- **No long-lived in-memory state.** Globals vanish when the worker stops. Persist anything you need across events to `storage` (e.g. `chrome.storage`), not a module variable.
- **Register event listeners at the top level**, synchronously on load, so the worker can be woken by the event. Listeners added later (inside a promise callback) may never fire.
- Use **alarms** for scheduling, not `setTimeout` across long gaps — the worker may be dead when the timer would fire.

This lifecycle mirrors a serverless function more than a running page; thinking of it that way prevents most MV3 bugs.

## Portability and distribution

The WebExtensions API is broadly shared, but Chrome and Firefox differ (Firefox supports promise-based `browser.*` APIs; some APIs are one-browser-only), so test on each target. Distribution goes through each vendor's store with its own review ([release and deployment](../build_and_release/deployment_strategies.md)). The UI is ordinary web work — see [DOM window managers](../web/dom_window_managers.md) and [state, forms and data fetching](../web/state_forms_and_data_fetching.md).

## Footnotes

[^mdn]: MDN Web Docs, *What are extensions?*. https://developer.mozilla.org/en-US/docs/Mozilla/Add-ons/WebExtensions/What_are_WebExtensions (accessed 2026-12-11).
