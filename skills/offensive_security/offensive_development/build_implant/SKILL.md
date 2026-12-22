---
name: build_implant
description: >
  Decide, document and operate safely when an authorized engagement needs its
  own implant: check-in, tasking, transport, failure behaviour, language and
  opsec. Use when planning custom C2 tooling; coding method lives in engineering.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/offensive_development/offensive_tooling_overview.md
  - ../../../../wiki/offensive_security/offensive_development/implant_design.md
  - ../../../../wiki/offensive_security/offensive_development/tooling_opsec.md
external: []
---

# Build Implant

**Use this when:** an engagement needs a custom implant and an existing C2 framework will not do. This skill records the design and opsec decisions; for the coding itself use the [Go](../../../engineering/languages/go/README.md), [C](../../../engineering/languages/c/README.md) or [Python](../../../engineering/languages/python/README.md) skills.

## Rules
- Only against systems/people you are authorized in writing to test, within the agreed scope and rules of engagement ([work_within_scope](../../methodology/work_within_scope/SKILL.md)).
- Build and test in a lab first; nothing untested runs on a client system.
- Every build has a kill condition or end date, and authenticates its operator server.
- One build per engagement: own keys, own infrastructure, logged in the tool register.

## Steps
1. Write the test objective (what the client wants measured) and confirm that a ready-made framework cannot meet it (build, fork or buy).
2. Decide and record: check-in model, tasking model, transport, functionality, failure behaviour, language, with the reason for each ([implant design](../../../../wiki/offensive_security/offensive_development/implant_design.md)).
3. Implement using the engineering language skill; review the result before running ([change_review](../../../engineering/practices/change_review/SKILL.md)).
4. Check the build against [tooling opsec](../../../../wiki/offensive_security/offensive_development/tooling_opsec.md): strings, metadata, keys.
5. Tell the white cell the build identifier and expected behaviour.
6. After the engagement: remove deployed copies, archive or destroy the build per data-handling terms, report what was used.

## Decisions
- If an existing framework meets the objective → use it; do not build.
- If the target environment limits the language → choose from what runs there.
- If the objective is detection testing → a predictable design is acceptable; say so in the plan.
- If a safety doubt appears (stability, scope edge) → stop and ask.
- If unsure → grill the maintainer.
