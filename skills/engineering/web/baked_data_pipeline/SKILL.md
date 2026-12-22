---
name: baked_data_pipeline
description: >
  Show third-party data (catalogues, stats, events, products) on a static site
  so it loads instantly, stays fresh, and never breaks when a source fails:
  baked JS data files, live browser refresh with a localStorage TTL cache, and
  a scheduled CI job for sources the browser can't reach. Use when a static
  site displays data from outside services.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/web/data_freshness_on_static_sites.md
external: []
---

# Baked Data Pipeline

**Use this when:** a static site shows data owned by someone else. Scope: static sites with no server.

## Rules
- **Two layers:**
  - **Baked:** a script generates a JS file (`window.X_DATA = {…}`) that the page loads up front. The page renders instantly and works even when every source is down.
  - **Live:** where a source allows cross-origin reads, the browser fetches fresh data, caches it in localStorage with a time-to-live, and re-renders.
- **Merge, don't replace.** Fields the browser can't get (e.g. play counts) stay baked and are merged into the live data **by a stable slug**. The slug function must be identical in the generator and the front end.
- **The live shaping function must produce exactly what the generator produces.** Write a comment in both places saying so.
- **A scheduled CI job** (e.g. a daily GitHub Action) refreshes the baked data for sources that need credentials, a server, or a real browser, and commits it only if something changed.
- **Every fetch is allowed to fail. Keep the previous value; never publish a zero or an empty list.** A blocked source means "nothing committed," never corrupted data.
- **Store each source's numbers separately** and sum them at build time, so totals are auditable and one source can be refreshed alone.
- A **manual-overrides file** for figures nobody can fetch (e.g. from a distributor dashboard). Tools merge it in and never overwrite it.
- After regenerating, **bump the cache busters** ([github_pages_hosting](../github_pages_hosting/SKILL.md)).

## Steps
1. For each source, note: can the browser read it (CORS)? Does it need credentials? A real browser? That decides which layer handles it.
2. Generator script (Python, [project_conventions](../../languages/python/project_conventions/SKILL.md)) → `js/<name>-data.js`. Give it a `--check` mode that reports drift.
3. Front end: render from the baked data, then `refresh()`: use the cache if it's fresh, otherwise fetch live, shape, merge baked fields, save to cache, re-render. On error, do nothing.
4. CI workflow: on a schedule plus manual dispatch; each fetch step set to `continue-on-error`; bump cache busters; commit only if the tracked files changed.
5. Add the generator to the project build ([build_automation](../../build_and_release/build_automation/SKILL.md)).

## Decisions
- If CI pushes straight to the main branch → document it, so contributors branch from a fresh pull.
- If a source needs a secret → it lives only in CI secrets, never in the repo or the page.
- If unsure → grill the maintainer.
