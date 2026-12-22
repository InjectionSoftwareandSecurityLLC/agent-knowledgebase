---
name: site
description: >
  Build, preview, check, or extend the knowledgebase's wiki site (KB//): render
  the Markdown to a static site, serve it locally, build a public site from an
  export, or add a domain theme. Use when the maintainer wants to view the wiki as a
  site, or when a new domain needs a theme.
sensitivity: public
wiki:
  - ../../../wiki/engineering/tooling/how_this_knowledge_base_is_built.md
external: []
---

# Wiki Site

**Use this when:** building or previewing the site, publishing an export as a site, or giving a new domain a theme. Full documentation: [core/site/README.md](../../site/README.md).

## Rules
- **The Markdown is the source.** Never edit `_site/`; it's generated and gitignored.
- **Privacy lives in [share](../share/SKILL.md).** A public site is always built from an export (`--source <export>`), never from the repository.
- **Dark only.** Body text plain and steady; effects only on headings, borders, badges, hover and graphics; everything still under reduced motion; WCAG AA text contrast (the build enforces it).
- **One design.** Extend it in the code; don't add theme switches or options.
- **Domain icons are static** (maintainer, 2026-12-12). A theme's domain glyph doesn't animate on its own; animation on **hover** is fine. Every glyph has its own hover move (maintainer, 2026-12-19); a new domain's glyph gets one too, in `base.css`.
- **New top-level domain → new theme** (and a large subdomain may get one). Follow "Adding a theme" in the README.

## Steps
1. Venv once: `python3 -m venv .venv && .venv/bin/pip install -r core/site/requirements.txt`.
2. `.venv/bin/python core/site/kbsite.py build`, then `serve` if nothing is listening on the port. `--bind 127.0.0.1` keeps it off the network.
3. Check pages in a real browser (desktop and phone widths): search (`/`), a sortable table, a footnote popup, any embeds. No console errors.
4. Fix any content failure the build reports (undefined footnotes, dependency problems) and look into every warning (oversized pages, table-of-contents leftovers). Family pages fill their `<!-- family-table -->` line from the `family:` tags; never write that table by hand. The table gets a **Purpose** column only when the family's versions sit in different sub-kind folders (`banishing/`, `invoking/`, ...); the folder name is the purpose, and rows sort by purpose, then tradition.
5. `build --check` exits 0 when `_site/` is current and every theme passes contrast.
6. Public: `share.py … --out <export>` → `build --source <export> --out <site>` → push `<site>` (plus `.nojekyll`) to a Pages repo.

## Decisions
- If a family page shows "No variants in this build" → no page in the build has `family: <id>` matching its file name; check the tags (the merge gate also flags this).
- If a page renders a struck-through link → the target isn't in this build (normal for exports), or the link is wrong in the Markdown.
- If the contrast check fails → lighten the named colour in that theme until it passes.
- If unsure → grill the maintainer.
