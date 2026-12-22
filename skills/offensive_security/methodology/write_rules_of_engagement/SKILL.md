---
name: write_rules_of_engagement
description: >
  Write the rules of engagement for an authorized security test: allowed and
  prohibited activities, schedule, communications, halt criteria, deconfliction
  and data handling, with a signature page. Use after scoping and before any
  testing begins.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/methodology/rules_of_engagement_and_scoping.md
  - ../../../../wiki/offensive_security/methodology/deconfliction_and_safety.md
external: []
---

# Write the Rules of Engagement

**Use this when:** the scope is agreed and the client needs the written rules that say how testing will happen. Runs after [scope_engagement](../scope_engagement/SKILL.md).

## Rules
- **Only against systems and people you are authorized in writing to test, within the agreed scope and rules of engagement.** The ROE is the document that makes the second half true.
- Allowed and disallowed activities are stated so there is no room for interpretation.
- There is always a halt mechanism, with a named holder, and a way to resume.
- The ROE is signed by the test lead and by senior management of the client before testing starts.

## Steps
Use this order (from the NIST template):
1. **Introduction.** Purpose, who is tested, who tests, scope reference, assumptions and limitations, risks and their mitigation.
2. **Logistics.** Named personnel on both sides; test schedule and hours; test sites and the access testers get; test equipment and how it is told apart from the client's.
3. **Communication.** Meeting rhythm (short daily: plans, progress, problems); status reports; the incident procedure; the 24/7 contact table.
4. **Halt and resume.** Criteria for stopping, who may call a halt, the stop word and how it is delivered, and how testing restarts.
5. **Targets.** In-scope list and the exclude list.
6. **Execution.** Allowed and disallowed activities per test type; whether files may be created, modified or run on targets and what happens to them after; non-technical components (interviews, physical entry, social engineering) with their approval rules.
7. **Deconfliction.** Source addresses and assets the team will use, registered with the client's contact; what happens when the defenders detect the test; escalation rules that keep a covert test from triggering real-world reporting.
8. **Safety.** Backups and restore checked first; critical systems and times to avoid; prohibited actions (destruction, unrecoverable data changes, threats, bribery, disclosure).
9. **Data handling.** What may be viewed or copied, how it is stored and moved, and when it is destroyed.
10. **Reporting.** What is delivered, when, and how it is protected.
11. **Physical work.** Add the on-person authorization letter: signatures and a number that is answered at any hour.
12. **Signature page.** Test lead and client senior management. Record the reference in the scope file.

## Decisions
- If the test is covert → add the white team, its channel, and the rule that real incidents are escalated, not tested.
- If an activity could hurt availability or people → default to prohibited unless the client names it as allowed.
- If the client wants a stop word → pick one that is easy to say and would never occur in the test itself; share it only with the holders.
- If unsure → grill the maintainer.
