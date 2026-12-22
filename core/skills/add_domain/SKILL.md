---
name: add_domain
description: >
  Create a new top-level domain (e.g. a new career, hobby, or field) or a new
  subdomain in the knowledgebase, with its router, indexes, and wiki area. Use
  when the maintainer wants the knowledgebase to cover something new.
sensitivity: public
wiki: []
external: []
---

# Add a Domain or Subdomain

**Use this when:** a new area of knowledge needs a home.

## Rules
- A **new top-level domain always starts with a [grill session](../grill/SKILL.md)** covering what it includes, what it excludes, its likely subdomains, and how it overlaps with existing domains.
- A **subdomain** inside an existing domain needs no approval. Create it and mention it ([structure](../../conventions/structure.md)).
- Names are a single underscore_case word or short phrase. A top-level domain name should be one word, because it becomes a skill name that tools discover.
- Never create empty subdomains "for later." Create them when the first item arrives.

## Steps

**New top-level domain `<d>`:**
1. Grill the maintainer. Confirm the name, a one-line scope, and optional accent colour/look for the wiki site theme.
2. Run [`scaffold_domain.py`](scaffold_domain.py) (try `--dry-run` first):
   ```sh
   .venv/bin/python -I core/skills/add_domain/scaffold_domain.py \
     --name <d> --summary "<one-line scope>" [--accent "#hex"] [--dry-run]
   ```
   It creates `skills/<d>/SKILL.md`, `wiki/<d>/README.md`, registers `<d>` in `skills/README.md`, `wiki/README.md`, and root `README.md`, generates a WCAG-AA-checked site theme (`core/site/static/css/themes/<d>.css` + rows in `core/site/kbsite.py`), and re-runs [setup](../setup/SKILL.md) so every configured harness loads the new router.
3. Refine the router's `description` if needed (it's the only part always loaded, so keep it sharp and compact) and customize the theme glyph/motif in [site](../site/SKILL.md) if desired.
4. Run `integrity_check.py` and commit: `domain: add <d>`.

**New subdomain `<d>/<s>`:**
1. Create `skills/<d>/<s>/README.md` and/or `wiki/<d>/<s>/README.md` from [index_readme](../../templates/index_readme.md), whichever side has content.
2. Add a row for it to the parent router or index. Move any related loose items into it and update their links.
3. Commit: `<d>: add subdomain <s>`.

## Filling out a whole domain

Scaffolding a domain (above) is step one; *building it out* is a bigger, repeatable process. The engineering domain was built this way on 2026-12-11 (~20 subdomains, ~180 articles and skills).

1. **Scope grill.** Pin what's in and out, the likely subdomains, the languages/tools to favour in examples, and what belongs in *other* domains (e.g. security techniques → the security domain). Note which existing repos are useful reference ([projects_vs_kb](../../conventions/projects_vs_kb.md): they inform the guidance but aren't held to it).
2. **Inventory and slice.** List every subdomain and its articles + paired skills in a private progress file. Each slice = one subdomain-ish batch that no other agent writes to.
3. **Delegate the slices** with the authoring brief ([delegate](../delegate/SKILL.md) → "Authoring a domain from sources"; [brief_authoring_template.md](../delegate/brief_authoring_template.md)). The lead re-gates and commits each; agents never run git. Finish a slice from the foreground if its agent hits the usage limit.
4. **Gate every slice** before committing: `code_check` → `merge_gate` → `cite_review --fetch` → fix → `integrity_check`. Keep `**Provisional:**` on unreviewed skills.
5. **Wire up navigation.** Add each new subdomain to the domain router and index as it lands — don't leave them unreachable from the top.
6. **Finalize with a grill:** confirm the defaults each slice chose, record new conventions, remove the `**Provisional:**` markers, and mark the build done. Queue questions as you go ([grill](../grill/SKILL.md)); don't end a large build silently ([workflow](../../conventions/workflow.md)).

## Decisions
- If the new domain overlaps heavily with an existing one → ask whether it should be a subdomain instead.
- If a subdomain's items are really children of another (e.g. a language section under `languages`) → nest it, and move with [`move_pages.py`](../wiki_tools/move_pages.py) so links follow.
- If unsure → grill the maintainer.
