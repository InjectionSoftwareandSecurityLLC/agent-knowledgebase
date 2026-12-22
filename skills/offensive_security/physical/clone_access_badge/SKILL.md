---
name: clone_access_badge
description: >
  Capture and clone a proximity/RFID access badge during an authorized
  physical assessment, and handle the captured credential data afterward.
  Use when badge cloning is an in-scope technique for a physical
  assessment.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/physical/badge_and_rfid_cloning.md
external: []
---

# Clone Access Badge

**Use this when:** badge/RFID cloning is explicitly in scope for an authorized physical assessment.

## Rules
- **Authorization names the badge population and reader systems, not just "badges."** Confirm the written scope covers the specific credential type and door systems before capturing anything. Only against systems/people you are authorized in writing to test, within the agreed scope and rules of engagement.
- **Captured credential data is client data.** Treat every captured badge ID the same way you'd treat a captured password: never stored longer than the engagement needs, never reused outside the engagement, never included in a report in a form that would let a reader reproduce the clone.
- **Identify the protocol before assuming the attack.** Low-frequency 125kHz systems (the common case) broadcast an unauthenticated identifier; some higher-frequency systems use real cryptographic authentication and will not clone the same way — confirm which is in front of you before claiming the finding.
- **A successful clone is a finding about the access-control system, not a trophy.** The report pairs the clone with the specific control (encryption, mutual authentication, reader range, anomaly detection) that was missing.

## Steps
1. Confirm in-scope badge types and reader systems against the written authorization.
2. Identify the card's frequency and protocol with a reader-writer tool (e.g. a Proxmark-class device) before attempting to clone — don't assume the protocol from the card's visible branding.
3. Capture the credential's identifier from range, consistent with the engagement's covert-entry plan (see [attempt_covert_entry](../attempt_covert_entry/SKILL.md)).
4. Write the captured identifier to a blank, compatible card to produce a working clone.
5. Test the clone only against the specific authorized reader(s); stop as soon as the finding is demonstrated — don't continue using a working clone beyond what the engagement needs.
6. Record the finding against the specific weakness (unauthenticated broadcast, legacy protocol, reader range) and the fix (encrypted/mutually authenticated credentials, reduced read range, anomaly detection on badge use).
7. Securely delete captured credential data and physical clones at the end of the engagement, per the client's data-handling agreement.

## Decisions
- If the badge uses a modern, mutually authenticated protocol rather than a legacy broadcast ID → document that the simple clone doesn't apply and note it as a positive finding, don't force the technique.
- If a captured identifier might belong to a real employee rather than a test badge → handle and report it as sensitive personal/access data, minimized in the writeup.
- If the clone works on a reader not explicitly in scope → don't test it there; note the exposure and confirm scope with the client before going further.
- If unsure → grill the maintainer.
