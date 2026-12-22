---
name: build_automation
description: >
  Give every code project one-command build and deploy automation, using
  whichever tool fits (bash script, Makefile, or another scripting language),
  with check and fast modes, soft-failing network steps, and sanity checks.
  Use when creating a project or changing how it builds or deploys.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/web/cache_busting_strategies.md
  - ../../../../wiki/engineering/build_and_release/build_automation.md
external: []
---

# Build Automation

**Use this when:** any code project is created, or its build or deploy changes. Scope: **universal.** Every project gets this.

## Rules
- **Every project has automation that makes building and deploying easy.** One command runs the whole thing.
- **The tool fits the job.** For simple projects: a bash script, a Makefile, or another scripting language. Pick the simplest one that covers the project. None of these is mandatory.
- **Idempotent:** safe to run repeatedly. It only rewrites what's out of date.
- **A `--check` mode** (or a `check` target) reports drift, **changes nothing**, and exits non-zero if anything is stale. It's useful before committing and in CI.
- **A fast mode** skips slow or flaky network steps when there are any.
- **Steps that call third parties fail soft:** warn, and keep the last good output. Steps that produce the site itself fail hard.
- **Sanity checks at the end:** generated sources parse, embedded payloads are present, packed outputs are newer than their sources.
- **Check prerequisites first** (venv, browsers, tools) and print the exact command to fix anything missing ([project_conventions](../../languages/python/project_conventions/SKILL.md)).
- **Readable output:** one heading per step, warnings and errors visibly different, a final summary of what changed.
- **Self-documenting:** usage sits in a header comment, and `--help` prints it.

## Steps
1. List the steps in dependency order: fetch, generate, pack, cache-bust, verify.
2. Choose the tool. Write the header comment with usage first.
3. Implement each step with a `step` heading and warn/fail helpers; track a failure flag; exit with it.
4. Add `--check`, plus a fast mode if needed.
5. Document the command in the project's README or project skill. Mirror the same steps in CI where relevant.

## Decisions
- If the build is a few commands with no conditions → a Makefile or a short script is enough.
- If it has logic (retries, parsing, data merging) → put that logic in the scripting language and keep the entry point thin.
- If unsure → grill the maintainer.
