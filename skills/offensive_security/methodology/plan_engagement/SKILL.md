---
name: plan_engagement
description: >
  Plan an authorized security engagement end to end: choose the engagement
  type, set the phases, assign roles, prepare labelled and disposable
  infrastructure, and set data handling. Use once scope and rules of
  engagement exist, before any testing starts.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/methodology/engagement_types.md
  - ../../../../wiki/offensive_security/methodology/engagement_lifecycle.md
  - ../../../../wiki/offensive_security/methodology/team_roles_red_blue_purple.md
  - ../../../../wiki/offensive_security/methodology/operational_security.md
  - ../../../../wiki/offensive_security/methodology/frameworks_and_standards.md
external: []
---

# Plan an Engagement

**Use this when:** the scope file and rules of engagement exist and the work needs a plan. If either is missing, go back to [scope_engagement](../scope_engagement/SKILL.md) first.

## Rules
- **Only against systems and people you are authorized in writing to test, within the agreed scope and rules of engagement.** Check with [work_within_scope](../work_within_scope/SKILL.md) before every phase.
- The plan fits the scope; never the other way round. A plan step that needs something outside the scope waits for a written scope change.
- Full spectrum: plan people, process and technology. Physical and social paths are planned with the same care as technical ones.
- Infrastructure is labelled, rebuildable and destroyable; tools and data touching a client are on the schedule for destruction.

## Steps
1. **Type.** From what the client needs answered: weakness inventory (vulnerability assessment), proof of impact on a system (penetration test), end-to-end detection and response under a realistic goal (red team), a named actor (adversary emulation, then [emulate_adversary](../emulate_adversary/SKILL.md)), or joint learning (purple).
2. **Phases.** Pre-engagement (done) → threat modeling and intelligence → reconnaissance → execution → reporting and replay → retest. Give each an owner, entry condition and exit product.
3. **Roles.** Name the authorizing owner, white team lead, red team lead, operators, and the blue-team side's emergency contacts. Name who holds the halt authority.
4. **Objectives.** Write 3 to 6 flags or goals that the client agrees matter; each must be inside the scope.
5. **Method.** Choose the paths (technical, social, physical) per objective; record the standard or framework terms used for reporting (ATT&CK technique IDs, kill-chain stage).
6. **Infrastructure.** Build per-engagement, from code, with its own accounts and keys. Register source addresses, domains, numbers and mailboxes with the client's deconfliction contact. Plan the teardown.
7. **Data.** Decide what evidence you need to prove access without collecting more than you must; set storage, encryption and destruction dates.
8. **Schedule and safety.** Dates inside the window, status rhythm, backup and restore checked, change freezes and outages avoided.
9. **Reporting and retest.** Agree the report audience, delivery date, replay workshop and the retest window.
10. **Review.** Walk the plan against the scope file with the red team lead and white team lead; record sign-off.

## Decisions
- If the client says "red team" but wants a list of vulnerabilities → propose a vulnerability assessment or pen test and say why.
- If a wanted objective needs a third party's system → get that party's permission first, or drop the objective.
- If the plan needs a technique that could cause an outage → write a safer variant or ask the client for an explicit allowance.
- If unsure → grill the maintainer.
