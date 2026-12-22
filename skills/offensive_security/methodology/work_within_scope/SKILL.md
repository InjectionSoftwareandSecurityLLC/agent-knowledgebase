---
name: work_within_scope
description: >
  The permission-to-act rule for any engagement: read the engagement's scope
  file first, work freely inside it, stop at its edge, and ask before touching
  anything when there is no scope file. Use before and during every action
  against a target, system, person or place in authorized security testing.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/methodology/authorization_and_legal_basis.md
  - ../../../../wiki/offensive_security/methodology/rules_of_engagement_and_scoping.md
  - ../../../../wiki/offensive_security/methodology/deconfliction_and_safety.md
  - ../../../../wiki/offensive_security/methodology/operational_security.md
external: []
---

# Work Within Scope

**Use this when:** about to do anything to a target in an engagement: scanning, logging in, sending a message, calling, entering a building, planting a device. Universal across the security domain; every other security skill assumes it.

## The gate
**Only against systems and people you are authorized in writing to test, within the agreed scope and rules of engagement.**

## Rules
- **Each engagement has one scope file** in its workspace: targets in scope, dates, what is off limits, who to call, and the authorization reference. [`scope_check.py`](../scope_check.py) scaffolds and validates it (`scope_check.py check <scope.md>` exits non-zero if the gate is not satisfied, so it can guard a pre-flight step); run it, and also check the file by hand against the list below.
- **Read it first.** Every session, before any action, even if you read it yesterday.
- **Inside it, work freely.** Do not stop to ask about a listed target, a listed method or a listed window. Asking about everything makes the rules pointless.
- **At its edge, stop.** Not listed means not allowed. Off-limits wins over in-scope when both match.
- **No scope file, or an incomplete one → ask before touching any target.** Missing authorization reference, missing dates, an end date in the past, or no contacts all count as no scope file.
- **The client's word covers the client's assets only.** A third-party host (cloud, ISP, hosting, managed security) needs its own permission, named in the file.
- **Scope changes only in writing,** from the person who signed. A verbal or chat "go ahead" is not a change.

## Steps
1. Find the engagement's scope file. If there is none, stop and ask the maintainer; offer to build one with [scope_engagement](../scope_engagement/SKILL.md).
2. Check it has: authorization reference, start and end dates (today is inside), in-scope targets, off-limits list, test types allowed, and at least one 24/7 contact.
3. Before each action, answer four questions: *Is the target listed? Is it off-limits? Is today in the window? Is this kind of action allowed?* Yes, no, yes, yes: proceed.
4. If the target resolves to something other than what is listed (a new address, another owner, a shared host), stop. Record it; do not touch it; send it to the contact.
5. Keep a timestamped log of what you did and from which assets, so the client can tell your activity from a real attack.
6. Stop at once, and tell the contact, when: a halt is called (by the white team or the stop word); you see signs of a real adversary; a system is degraded; the end date passes; a person is distressed or at risk.
7. At the end, remove what you installed and destroy engagement data on the schedule in the rules.

## Decisions
- If the action is passive and public (reading a website, looking up public records) and the file does not say → ask; do not assume.
- If a finding leads to something just outside scope → report it and ask for a scope addition; do not "just check".
- If the scope file and the signed document disagree → the signed document wins; stop and fix the file.
- If in doubt about a person (social engineering) or a place (physical) → treat it as off-limits until named in scope.
- If unsure → grill the maintainer.
