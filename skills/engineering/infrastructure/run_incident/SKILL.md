---
name: run_incident
description: >
  Run a production incident: declare it, assign an incident commander, keep one
  live document, mitigate before diagnosing, communicate on a schedule, hand
  off explicitly and write a blameless postmortem. Use when something in
  production is broken or when preparing the on-call process.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/infrastructure/incident_response.md
  - ../../../../wiki/engineering/infrastructure/reliability_and_slos.md
  - ../../../../wiki/engineering/infrastructure/observability.md
external: []
---

# Run an Incident

**Use this when:** production is degraded or down, or a near miss needs a postmortem. A solo operator takes every role below in turn and still writes the document.

## Rules
- **Declare early.** It is an incident if any is true: a second team is needed; customers can see it; it is unsolved after an hour of concentrated analysis. Anyone on call may declare.
- **One incident commander.** They coordinate and do not type the fix. Absent a delegate, they hold every role.
- **Only the operations lead changes the system.** Everyone else suggests through the lead. No freelancing.
- **Priority order:** stop the bleeding, restore service, preserve evidence. Root cause comes later.
- **One live incident document** (not hosted on the failing system), newest facts at the top, every action logged with time and person.
- **Prefer reversible mitigations:** rollback, feature flag off, add capacity, shed load, fail over.
- **No secrets** in the channel or document.
- **Updates on a schedule** to stakeholders, even "no change"; name the next update time.
- **Handoff is explicit** and acknowledged: "you are now the incident commander, okay?" and the old commander stays until the answer.
- **Blameless postmortem** for every incident that meets your criteria, with owned, dated actions.

## Steps
1. Declare: open a channel, create the document, name the incident commander, ops lead and communications lead.
2. Record impact in plain words and numbers: what users see, since when, how many.
3. Check recent changes first (deploys, config, certificate or DNS changes, expiring credentials); revert the most recent suspect.
4. Mitigate; log each action as it is taken; confirm with the golden signals (see `add_observability`) that the mitigation worked.
5. Send updates at the agreed interval. When recovered, say so and say what is still being watched.
6. Before closing: capture logs, graphs and timestamps; list temporary changes to revert.
7. Hold the postmortem soon after, while memory is fresh: summary, impact, timeline, contributing causes (never "human error"), what went well, actions with owner and date.
8. Compare impact with the SLO and update the error budget.
9. Track the actions to completion like any other work.

## Postmortem triggers (set yours in advance)
- User-visible downtime above your threshold; data loss of any kind; on-call intervention such as a rollback or traffic reroute; resolution time above your threshold; a monitoring failure. Any stakeholder may request one.

## Decisions
- If the cause is unknown and the last change is recent → revert it before theorising.
- If data may be lost or corrupted → stop writes first; plan the restore with `backups` before touching it.
- If the responders are tired or panicking → hand off command, and say why.
- If it recurs → the postmortem actions failed; escalate them.
- If the incident may be a compromise rather than an outage → also [respond_to_security_incident](../../../defensive_security/incident_response/respond_to_security_incident/SKILL.md).
- If unsure → grill the maintainer.
