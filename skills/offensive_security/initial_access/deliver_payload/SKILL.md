---
name: deliver_payload
description: >
  Choose and package an initial-access payload for delivery: an attachment
  (document, archive, executable) or a link, picking the container and
  evasion details that get it opened and executed. Use when a campaign's
  rules of engagement specify a payload delivery objective rather than only a
  pretext test.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/initial_access/phishing_payloads_and_delivery.md
  - ../../../../wiki/offensive_security/initial_access/malicious_documents.md
  - ../../../../wiki/offensive_security/initial_access/payload_handoff_to_c2.md
external: []
---

# Deliver Payload

**Use this when:** the engagement's rules of engagement authorize a payload-execution objective (not only a click-tracking or awareness measurement), and the payload needs to be chosen, built or packaged before a campaign sends it.

## Rules
- Only against systems/people you are authorized in writing to test, within the agreed scope and rules of engagement ([work_within_scope](../../methodology/work_within_scope/SKILL.md)). The rules of engagement must explicitly cover payload execution, not just phishing susceptibility measurement — confirm this before building anything that runs code.
- Match the container to what the mail path will actually pass: executables and many archive types are commonly stripped at the gateway, while Office documents, PDFs and plain links usually are not — see [malicious_documents](../../../../wiki/offensive_security/initial_access/malicious_documents.md) for the three ways a document payload can run.
- Never ship a payload against a live target without first testing the full chain (delivery, execution, callback) in the engagement's own lab or against a disposable test account.
- The callback destination and credentials are the engagement's infrastructure only — never a shared or default C2 listener.
- Log every payload sent: target, timestamp, container type, and the infrastructure it points to, for the engagement's own record and for [work_within_scope](../../methodology/work_within_scope/SKILL.md)'s activity log.

## Steps
1. Confirm the objective: a logged click (no payload needed), a logged credential (see [build_landing_page](../build_landing_page/SKILL.md)), or actual code execution (this skill).
2. Pick the container: a macro-bearing Office document for the lowest up-front cost, a template-injection document to avoid macro-content detection signatures, or a link to a page that drops a payload on load — see [malicious_documents](../../../../wiki/offensive_security/initial_access/malicious_documents.md) for the tradeoffs.
3. Build or select the pretext wrapper for the container (file name, icon, and for an archive, a password and the instructions to open it) — see [craft_pretext](../../social_engineering/craft_pretext/SKILL.md) and [lures_and_payload_pretexts](../../../../wiki/offensive_security/social_engineering/lures_and_payload_pretexts.md).
4. Wire the payload's first check-in to the engagement's own C2 or logging infrastructure before it's ever sent — see [payload_handoff_to_c2](../../../../wiki/offensive_security/initial_access/payload_handoff_to_c2.md) for what that handoff needs to do.
5. Test the full chain end to end in the lab: open the container, confirm execution, confirm the callback arrives.
6. Hand the finished payload to the campaign ([plan_phishing_campaign](../../social_engineering/plan_phishing_campaign/SKILL.md)) or attach it to the delivery mechanism the engagement specifies.

## Decisions
- If the rules of engagement only cover measuring susceptibility (who would click or submit) → stop at [build_landing_page](../build_landing_page/SKILL.md); don't add execution.
- If the target's mail defenses are known to block macros → prefer template injection or a link-based payload instead.
- If building the actual implant logic that runs after execution → that is the *offensive_development* subdomain's work, once it lands; this skill covers getting it delivered and opened, not building it.
- If unsure → grill the maintainer.
