---
name: integrity
description: >
  Keep the whole knowledgebase consistent as it changes: wiki, skills,
  conventions and tools checked together, so every link, dependency, router,
  tool reference and model recommendation follows a change. Use after any
  change to tools, skills, conventions or folder layout, after every merge
  of subagent work, and before ending a session.
sensitivity: public
wiki: []
external: []
---

# Integrity

**Use this when:** anything changed that other parts of the knowledgebase depend on: a tool added or renamed, a skill added, a convention changed, pages moved or relabelled, subagent work merged.

The knowledgebase is one system. A change is not finished when its own files are right; it's finished when everything that should know about it does: the router lists the new skill, the skill that owns a tool documents it, the delegate skill knows the tool exists and which model can run it, links and `depends` follow moved pages, nothing points at a script that's gone (maintainer, 2026-12-08).

## The check

`.venv/bin/python -I core/skills/integrity/integrity_check.py [--quick]` (its docstring lists every check). In short:

- **gate:** the [merge gate](../delegate/merge_gate.py) over every page: front matter, dead links, links missing `](`, public→private links, families, plus the site build.
- **routers:** every core skill in [core/SKILL.md](../../SKILL.md); every domain skill reachable from a router.
- **tools:** every script compiles, has a usage docstring, is named in its own skill, and (core tools) is in the [delegate](../delegate/SKILL.md) skill's tool list with what it's for.
- **references:** no page names a script that doesn't exist.
- **orphans** (warning): wiki pages nothing links to.

Accepted exceptions live in [known_exceptions.txt](known_exceptions.txt), one per line with its reason and the decision it waits on. An entry that stops matching is reported, so the list can't go stale. Never add an entry to make a real error go away.

## The full health audit

`.venv/bin/python -I core/skills/integrity/kb_health.py [--quick] [--skip-export] [--json]` runs the full deterministic anti-degradation check ([maintenance](../../conventions/maintenance.md)) with zero LLM tokens: always-loaded token budget (`AGENTS.md`, router descriptions, `core/tasks.md`), oversized skills/pages, `integrity_check.py`, `skill_lint.py` ("lessons, not logs" + hard size caps: normal skill 6k warn / 12k error, router description 450 warn / 700 error), `setup.sh --check`, `_drafts/`/`Provisional:`/unverified-AI/`last_verified` freshness, and `share.py --dry-run` export readiness. Use `--json` for the KB Harness Health tab.

Run `.venv/bin/python -I core/skills/integrity/skill_lint.py [PATH ...] [--strict] [--json]` standalone (or via `kb-tool lint`) to check skills before committing.

## The validation pass

1. **Who:** the lead after every merge and at the end of a session. For a large change, a validation subagent may run the check and fix the **mechanical** findings: a missing router row, a tool missing from its skill, a dead link to a moved page ([wiki_tools](../wiki_tools/SKILL.md) `move_pages.py` fixes those). That's tool-backed work, so **Haiku** ([delegate](../delegate/SKILL.md), "Tools make cheaper models enough"); the lead validates.
2. **Judgement stays with the lead:** what a new tool is *for*, which model fits it, how a skill should describe it, and every exception. A new tool is not done until its own skill documents it and the delegate skill lists it with a model.
3. **Report** what the check found and fixed with the merge, and any error left (with why).

## Rules
- **Zero errors before ending a session**, or each remaining one named to the maintainer.
- **Fix the check, not the symptom:** a false positive gets a narrower rule in the script (with a comment), not an exception, unless it's a one-off.
- **New kinds of drift get a check:** when a mismatch slips through that a script could catch (as the dead and merged-bracket links did on 2026-12-08), add it here ([workflow](../../conventions/workflow.md), "Codify what repeats").
