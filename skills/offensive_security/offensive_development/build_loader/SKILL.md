---
name: build_loader
description: >
  Decide, document and operate safely when an authorized engagement needs its
  own loader: separation from payload, gating, injection trade-offs and what
  defenders detect. Use when planning execution tooling.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/offensive_development/loaders_and_injection.md
  - ../../../../wiki/offensive_security/offensive_development/in_code_evasion.md
  - ../../../../wiki/offensive_security/offensive_development/tooling_opsec.md
external: []
---

# Build Loader

**Use this when:** a test needs a purpose-built way to start a payload on a host. This skill covers design and detection considerations only.

## Rules
- Only against systems/people you are authorized in writing to test, within the agreed scope and rules of engagement ([work_within_scope](../../methodology/work_within_scope/SKILL.md)).
- Gate execution to the intended host so the tool cannot run on an out-of-scope machine.
- Never inject into production-critical processes unless the rules of engagement say so.
- Lab first; record the build identifier for the white cell.

## Steps
1. Write the detection objective the loader supports.
2. Prefer the simplest execution that meets it; justify any injection ([loaders and injection](../../../../wiki/offensive_security/offensive_development/loaders_and_injection.md)).
3. List the behaviours defenders can see (see [in-code evasion](../../../../wiki/offensive_security/offensive_development/in_code_evasion.md)) and share them in the debrief.
4. Plan cleanup and removal before deployment.
5. Check the build per [tooling opsec](../../../../wiki/offensive_security/offensive_development/tooling_opsec.md).

## Decisions
- If a simple method tests the objective → use it.
- If the target process could destabilise → pick a disposable one or stop.
- If unsure → grill the maintainer.
