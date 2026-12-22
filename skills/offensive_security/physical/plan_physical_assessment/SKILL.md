---
name: plan_physical_assessment
description: >
  Plan an authorized physical security assessment: scope the premises and
  parties that must sign off, build the recon-to-breach plan, and set the
  communication and deconfliction plan before anyone goes on-site. Use when
  standing up a physical engagement or physical workstream of a larger
  red team engagement.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/physical/physical_red_teaming.md
  - ../../../../wiki/offensive_security/physical/physical_safety_and_legal.md
external: []
---

# Plan Physical Assessment

**Use this when:** scoping or kicking off a physical assessment, standalone or as one workstream of a larger red team engagement.

## Rules
- **Authorization gate, first and always.** Only plan or act against premises and people a client has authorized in writing, within agreed scope and dates and rules of engagement. With no written scope for a given site, plan nothing against it. If `scope_check.py` or an equivalent engagement scope file exists for this engagement, it is the source of truth; if it doesn't yet, that's the first deliverable, not a detail to fill in later.
- **Every legal occupant of the premises, not just the client.** Identify who owns or controls each location in scope, and confirm the client's authorization actually reaches each of them — a tenant cannot authorize testing a shared building's lobby or a landlord's security contractor. See [physical_safety_and_legal](../../../../wiki/offensive_security/physical/physical_safety_and_legal.md).
- **Recon before technique.** Don't pick an entry technique or a tool before [conduct_physical_recon](../conduct_physical_recon/SKILL.md) has mapped the site; the site decides the technique, not the other way round.
- **A communication and deconfliction plan is mandatory**, not optional: who the testers call if challenged, who at the client can verify the engagement in real time, and whether/how law enforcement is pre-notified.

## Steps
1. Confirm or create the written engagement scope: premises in scope (by address, not just by client name), dates and time windows, in-scope and explicitly out-of-scope techniques (e.g. lockpicking yes/no, physical damage yes/no, social engineering yes/no), and emergency contacts.
2. Identify every party with legal control over each premises (owner, tenant, shared-building management, on-site security contractor) and verify the client's authorization reaches each one, getting additional sign-off where it doesn't.
3. Confirm the authorization is signed by someone with actual authority to grant it — typically an officer of the company, not IT or facilities staff alone.
4. Decide, with the client, whether and how to notify local law enforcement ahead of time, and record who was contacted and when.
5. Hand off to [conduct_physical_recon](../conduct_physical_recon/SKILL.md) for the site survey, then build the entry plan once recon findings are in: candidate ingress points, time windows, exit/rendezvous points if the team splits up, and the communication plan reaching the client's point of contact.
6. Verify every contact and phone number on the authorization document before the team goes on-site.
7. Rehearse the plan and check equipment before scheduling the breach attempt.

## Decisions
- If the premises is shared or multi-tenant → get explicit sign-off from the building's own controlling party, not just the client.
- If a technique isn't explicitly listed as in-scope → treat it as out of scope until the client confirms otherwise in writing.
- If the signatory's authority to grant physical testing is unclear → ask for an officer-level signature before planning further.
- If unsure → grill the maintainer.
