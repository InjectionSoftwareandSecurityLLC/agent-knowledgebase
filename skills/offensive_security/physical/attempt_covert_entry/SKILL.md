---
name: attempt_covert_entry
description: >
  Attempt a physical entry (tailgating, piggybacking, lock or latch bypass,
  badge-reader defeat) against an authorized target during a physical
  assessment. Use only after plan_physical_assessment and
  conduct_physical_recon are complete and the engagement's written
  authorization is in hand.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/physical/entry_techniques_and_bypass.md
  - ../../../../wiki/offensive_security/physical/locks_and_bypass.md
  - ../../../../wiki/offensive_security/physical/alarms_and_sensors.md
  - ../../../../wiki/offensive_security/physical/physical_safety_and_legal.md
external: []
---

# Attempt Covert Entry

**Use this when:** about to attempt a physical entry technique against a specific, authorized location during a physical assessment.

## Hard gate — check before anything else

Do not proceed past this section until every item is true:

1. **Written authorization exists for this exact premises**, signed by someone with actual authority over it (typically a company officer, and — for shared or multi-tenant buildings — the building's own controlling party too). Only against systems/people/premises you are authorized in writing to test, within the agreed scope and rules of engagement.
2. **The authorization is physically with the operator** (a letter, a printed form, a verifiable phone contact), carryable and producible the moment anyone — guard, employee, or police — challenges the attempt. A verbal or emailed-only authorization is not sufficient for this step.
3. **The technique about to be attempted is explicitly in scope** (e.g. the authorization names lockpicking, tailgating, or badge cloning specifically — not just "physical testing" in the abstract).
4. **The current date and time fall inside the authorized window.**
5. **At least one emergency/verification contact on the authorization is confirmed reachable right now** — call or message to check, don't assume.

If any of the five is false or uncertain, **stop. Do not attempt entry.** Return to [plan_physical_assessment](../plan_physical_assessment/SKILL.md) to resolve the gap. See [physical_safety_and_legal](../../../../wiki/offensive_security/physical/physical_safety_and_legal.md#when-authorization-was-not-enough) for what happens when this gate is treated as a formality.

## Rules
- **No tools or techniques outside the authorized scope**, even if they would obviously work.
- **Recon and entry are different risk categories.** Carry only what the current, authorized attempt needs — don't carry a full kit "just in case" into a phase that doesn't call for it.
- **Know the stop condition before starting.** Decide, before the attempt, what disengages it (time window ending, guard escalation, anything that isn't going to plan) and follow that decision when it happens rather than pushing further.
- **If challenged, identify immediately and produce the authorization.** Do not argue jurisdiction, do not escalate, do not attempt to continue the technique after being challenged by anyone with apparent authority over the site.

## Steps
1. Re-confirm the hard gate above, specifically for the premises and technique about to be attempted.
2. Select the technique the recon findings actually support (see [entry_techniques_and_bypass](../../../../wiki/offensive_security/physical/entry_techniques_and_bypass.md) and [locks_and_bypass](../../../../wiki/offensive_security/physical/locks_and_bypass.md)) — don't force a technique the site wasn't cased for.
3. Account for the sensors covering the entry point (see [alarms_and_sensors](../../../../wiki/offensive_security/physical/alarms_and_sensors.md)) before attempting: know whether the attempt is expected to trigger an alarm, and whether that's acceptable to the test's goals.
4. Attempt the technique within the authorized window, carrying the authorization and verified emergency contact information.
5. If challenged: stop the technique, identify as the authorized tester, and produce the authorization document immediately.
6. Document the outcome (succeeded/failed/detected) immediately afterward, tied to the specific control that held or failed — not just "got in" or "didn't."

## Decisions
- If the hard gate fails on any point → stop, do not attempt entry, resolve with [plan_physical_assessment](../plan_physical_assessment/SKILL.md).
- If an entry succeeds but trips a sensor or alarm → that is still a valid, reportable outcome; don't treat "didn't get caught" as the bar for success.
- If challenged by anyone — guard, police, employee — → stop immediately, identify, and produce authorization; never attempt to talk or bluff past a direct challenge.
- If the technique that would work isn't in the authorized scope → don't attempt it; go back to the client for scope expansion first.
- If unsure → grill the maintainer.
