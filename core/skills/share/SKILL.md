---
name: share
description: >
  Export part of the knowledgebase (chosen domains, up to a chosen
  sensitivity level) as a clean copy someone else can adopt. Use when the
  maintainer wants to share, publish, or hand off knowledge.
sensitivity: public
wiki:
  - ../../../wiki/engineering/tooling/how_this_knowledge_base_is_built.md
external: []
---

# Share

**Use this when:** the maintainer wants to give someone part of the knowledgebase.

## Rules
- Export into a **new folder outside the repository**. Never modify the source.
- **Public only by default.** Without an explicit declaration, only `public` files are exported.
- **`attributed` and `personal`:** included only when the maintainer **declares** them for this export, by label, domain or file (e.g. "include personal from projects/jonesrx"). Never infer a declaration.
- **`private`: only after a triple confirmation.** Ask three separate times, each naming the exact files, and stop at the first answer that isn't a clear yes. This covers `grill_sessions/` too.
- **Always excluded:** `core/state.md` and `core/tasks.md` (the maintainer's working state). `_drafts/` unless the maintainer asks for them. `skills/projects/` unless the maintainer names a project, and then its labels still apply. `core/harness/` and `core/third_party/` are excluded by default even in full-KB exports unless `--include-harness` is explicitly passed.
- **Content-only by default for packs:** `--pack` exports **only** `PACK.md` plus the selected `skills/` and `wiki/` content (zero `core/`, zero `AGENTS.md`/`CLAUDE.md`/KB machinery). Pass `--with-core` only when the maintainer explicitly wants an adoptable KB scaffold; pass `--content-only` to strip `core/` from a `--domains` export too.
- **Inspect and report the folder manifest before handing over any export:** always show the maintainer the exact folder-by-folder breakdown printed by `share.py` (and any unlabeled files) so nothing rides along unexpectedly.
- **Exported `attributed` files get a header line** right after the front matter: `> "The maintainer" in this file is <Name> (<title>).` Name and title come from [identity](../../identity.md), using the title of the file's domain. `core/identity.md` itself is `attributed`, so it's exported only when declared.
- Never push, upload, or publish anything. Hand the folder to the maintainer.
- **Export what's committed.** In a git repository the export comes from the last commit, so uncommitted or untracked work (another chat's, half-finished) never leaks into it. Commit first; `--worktree` exports the working folder as it is, only when the maintainer asks.

## The script
[`share.py`](share.py) does steps 2–8 and prints the report. Standard library only. Run `core/skills/share/share.py --help` for the options. Typical runs:

```sh
core/skills/share/share.py --oss --out ~/exports/kb-oss --strict-leaks                      # full OSS distribution export
core/skills/share/share.py --domains engineering --out ~/exports/engineering --dry-run      # look first
core/skills/share/share.py --domains engineering --out ~/exports/engineering
core/skills/share/share.py --domains offensive_security --declare attributed --out ~/exports/offsec
core/skills/share/share.py --project my_app --declare personal:skills/projects --out ~/exports/my_app
core/skills/share/share.py --domains engineering --private grill_sessions/<file>.md --out …  # asks three times
core/skills/share/share.py --pack devsecops --out ~/exports/devsecops                        # content-only pack (no core/)
core/skills/share/share.py --pack devsecops --with-core --out ~/exports/devsecops-kb         # pack + adoptable KB scaffold
core/skills/share/share.py --domains engineering --content-only --out ~/exports/eng-only     # skills/ + wiki/ only
```

**Packs** are curated sets across domains, for giving someone one topic rather than whole domains. A pack is a Markdown file in [`packs/`](packs/README.md): who it's for, where to start, and its paths as list lines (`` - `skills/<d>/<s>/` ``). `--pack NAME` exports those paths, the articles each chosen skill's `wiki:` header names, and the routers and indexes above them (rows for anything outside the pack are dropped), **content-only by default** (no `core/`, no `AGENTS.md`/`CLAUDE.md`/`README.md`). Labels still apply, and the pack file becomes the export's `PACK.md`. Write a pack's links relative to the pack file; the export rebases them. Pass `--with-core` only if the recipient should receive the KB's own core conventions and scripts (still excluding `core/harness/` and `core/third_party/` unless `--include-harness` is passed).

**Carrying a fix to an existing open-source checkout:** use [`port.py`](port.py), not a new export, which would overwrite the public copy's own commits. It exports both private commits the same way, applies only the difference, merges files the public copy has changed, lists conflicts, and stops on a possible leak. Then it runs the unit tests there and reports new failures. It never commits; review the diff and commit yourself.

```sh
core/skills/share/port.py <commit before the change> --to ~/exports/kb-oss --dry-run
.venv/bin/python core/skills/share/port.py <commit before the change> --to ~/exports/kb-oss   # .venv: its tests need pytest
```

**Versions:** the public repository uses SemVer, and every push to it is a release (maintainer, 2026-12-23; first tag `v1.0.0`). Before asking for the OK to publish:
1. Pick the step from the last tag: MAJOR if existing setups must change something, MINOR for new features, skills or articles, PATCH for fixes and docs, including a setting or background job that is only there to make the fix work.
2. Set `version` in the private `pyproject.toml` and `oss_docs/injection-status.json`, port them with the change, commit, then put an annotated tag `vX.Y.Z` on that commit with a line on what changed.
3. Name the version when asking. The OK covers `main` and that tag, sent together. Never move a tag that has been published.
4. After the push, ask whether to make the release page from the tag's notes: `gh release create vX.Y.Z --verify-tag --notes-file FILE`.

- `--declare LABEL[:PATH]` covers `attributed` and `personal`, everywhere or under one path. `--private FILE` runs the triple confirmation in the terminal; an agent must still ask the maintainer the three times itself and never answer for them.
- Templates are always exported (their label is for the files made from them).
- If `core/identity.md` isn't declared, the export gets a blank identity file for the recipient instead.
- Links to `core/state.md` and `core/tasks.md` are kept, because setup creates those for the recipient.
- The leak scan flags the maintainer's name or titles in `public` files (unless `core/identity.md` is part of the export, i.e. the maintainer chose to be credited), home-directory paths, email addresses, md5crypt hashes and credential-like assignments. It reports; it never fixes.
- **Assets follow their pages.** A file under `wiki/` that isn't Markdown (an image, audio) has no label of its own, so it's exported only if an exported Markdown file links to it. An `attributed` article's figures stay out of a public export.

Leak scan notes: the maintainer's name, each title, and each work named in a title (e.g. a book's title) are flagged in `public` files. The one allowed exception is a verified Modern Analysis's credit line, `Analysis by <credit>, verified <date>.` ([sources](../../conventions/sources.md#crediting-the-maintainer)).

## Steps
1. Ask the maintainer: which domains, where to put the export, and whether anything above `public` is declared. If `private` is requested, run the triple confirmation now.
2. Copy `README.md`, `AGENTS.md`, `CLAUDE.md`, `.gitignore`, and `core/` (minus the exclusions above; `core/identity.md` only if `attributed` is declared).
3. Copy `skills/<d>/` and `wiki/<d>/` for each chosen domain, keeping only `public` files plus whatever was declared or triple-confirmed.
4. Rewrite `skills/README.md`, `wiki/README.md`, and the root README's domain table so they list only the exported domains.
5. **Check links.** For each `external:` entry or link that points to something not exported, keep the declaration (its `by` and `summary` still help the reader) and change the link text to say it isn't included.
6. **Add the header line** to every exported `attributed` file.
7. **Check for leaks.** Read the exported files for the maintainer's name or titles in `public` files, other personal names, client details, credentials, paths, or anything not abstracted. List what you find. Don't silently fix it.
8. Report back: the **folder-by-folder manifest** (and any unlabeled files), what was excluded and why, dangling links, and any possible leaks. Confirm the manifest matches what the maintainer asked to share before handing over a zip or folder.

## Decisions
- If a needed index lists an excluded file → remove that row in the export.
- If a `public` file looks sensitive → flag it; the label might be wrong in the source too.
- If unsure → grill the maintainer.
