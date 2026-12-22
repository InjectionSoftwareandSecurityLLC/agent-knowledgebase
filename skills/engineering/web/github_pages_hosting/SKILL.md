---
name: github_pages_hosting
description: >
  Host a static site on GitHub Pages the maintainer's way: plain HTML/CSS/JS,
  Jekyll used only to exclude build files, custom domain, content-hash cache
  busting, local preview over HTTP, and browser-automation testing. Use when
  creating, deploying, previewing, or testing a static site.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/web/github_pages_and_jekyll.md
  - ../../../../wiki/engineering/web/cache_busting_strategies.md
external: []
---

# GitHub Pages Hosting

**Use this when:** a site is (or will be) served by GitHub Pages. Scope: static sites.

## Rules
- **Plain static files.** Pages publishes the repo as-is from `main`. There's no framework and no build step on GitHub's side.
- **Use Jekyll only as a filter.** Leave it on, but use `_config.yml` purely for `exclude:`, which keeps build-only files (tools, raw data, scripts, requirements) out of the published site while they stay visible in the repo. No front matter in pages.
- **Custom domain** through a `CNAME` file in the repo root.
- **Cache-bust every local asset with a content hash**, e.g. `file.js?v=<hash of its contents>`, rewritten by a script. Never bump version numbers by hand. Pages doesn't let you set cache headers, so this is the only reliable way to make returning visitors get the new files.
- **Preview over HTTP, never `file://`**, because `fetch()` and modules break. Use `python3 -m http.server` from the repo root. It listens on every network interface by default. Optional: add `--bind 127.0.0.1` to keep the preview on this machine. Leave it off when testing from a phone on the same network (`http://<laptop-ip>:8000`).
- **Test in a real browser:** agents start the server if one isn't already listening, then drive the page with browser automation (e.g. Playwright tools), checking both the desktop and phone widths.
- Open source is fine. Anything that must stay private is gitignored ([client_side_puzzles](../client_side_puzzles/SKILL.md)), not just hidden from the site.

## Steps
1. Create the repo with `index.html`, `css/`, `js/`, `img/`, `assets/`, plus `tools/` and `data/` for build-only material.
2. `_config.yml` with an `exclude:` list covering every build-only path. Add `CNAME` if there's a custom domain.
3. A cache-buster script that rewrites every `?v=` to a short content hash. Run it as part of the build ([build_automation](../../build_and_release/build_automation/SKILL.md)).
4. Develop: `python3 -m http.server`, then open `http://localhost:8000`.
5. Ship through the maintainer's release flow (usually a feature branch → PR → `main`). Pages publishes automatically.

## Decisions
- If CI commits to `main` (e.g. scheduled data refreshes) → feature branches must start from a freshly pulled `main`.
- If the site needs server logic → it's no longer a Pages site. Grill the maintainer about hosting.
- If unsure → grill the maintainer.
