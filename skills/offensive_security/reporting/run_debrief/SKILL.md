---
name: run_debrief
description: >
  Plan and run the debrief after an authorized security engagement: leadership
  readout, technical walkthrough, blue-team replay (hotwash), optional
  purple-team session, and process feedback. Use when preparing or leading the
  readout with a client or their defenders.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/reporting/debrief.md
  - ../../../../wiki/offensive_security/reporting/audiences_executive_vs_technical.md
external: []
---

# Run a Debrief

**Use this when:** closing out an engagement you were authorized in writing to conduct. Only against systems and people you are authorized to test, within the agreed scope and rules of engagement. A purple-team element that re-runs attack steps is a new activity: it needs its own written authorization, scope, rules of engagement and deconfliction contacts.

## Rules
- Layered sessions: leadership first, then engineers, then defenders. Match attendance to the sensitivity of what is shown.
- Blameless: the subject is controls and process, not people.
- Facts before opinions: walk the timeline first, judge after.
- Give specific credit to what the defenders did well.
- Say what the result does not prove (time, scope and rule limits).
- Every session ends with named owners and dates.
- Urgent findings are not saved for the debrief.

## Steps
1. Prepare: final or draft report, activity log, evidence manifest, detection notes. Deliver the red-team timeline to the blue team ahead of the replay and ask them for their own timeline.
2. Leadership readout (30 to 60 minutes): objective, result, three to five themes, decisions requested, roadmap.
3. Technical walkthrough: findings in priority order; for each, what, where, proof, fix, what the owner needs. Log every question as a gap in the written finding.
4. Blue-team replay: one shared timeline; per attacker action record telemetry that should exist, seen, alerted, responded, gap and fix. Red team states how far each scenario progressed and what more was possible with more time.
5. Optional purple session: only with authorization; for each gap, repeat or vary the action while defenders watch their tools; tune until detected; record the change.
6. Feedback: what worked, what to improve, on the engagement and on the process, from all sides.
7. Close: owner and date per action, artifacts-left-behind list, retest scope and date, named contact.
8. Write up: updated replay table and action list; send with the report; record lessons for the next engagement (abstracted, no client data).

## Decisions
- If the defenders were not told about the test → agree in advance who joins the replay and when they are informed.
- If logs have gaps → state them; argue neither side's version of events past the evidence.
- If a defender is singled out → move the point to the control or process.
- If leadership wants only a summary → still run the replay with the defenders; it is where the detection value is.
- If unsure → grill the maintainer.
