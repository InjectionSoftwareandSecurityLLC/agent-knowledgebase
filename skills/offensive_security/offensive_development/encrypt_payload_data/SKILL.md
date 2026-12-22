---
name: encrypt_payload_data
description: >
  Decide, document and operate safely when protecting payloads or collected
  data in authorized engagement tooling: encoding versus encryption, key
  handling and what defenders see. Use when a tool must hide or protect data.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/offensive_development/payload_encoding_and_encryption.md
  - ../../../../wiki/engineering/secure_coding/applied_cryptography.md
external: []
---

# Encrypt Payload Data

**Use this when:** tooling for an engagement must keep payloads or collected data unreadable at rest or in transit. For correct cryptography use [applied cryptography](../../../../wiki/engineering/secure_coding/applied_cryptography.md); this skill covers only the decisions.

## Rules
- Only against systems/people you are authorized in writing to test, within the agreed scope and rules of engagement ([work_within_scope](../../methodology/work_within_scope/SKILL.md)).
- Encoding is not protection. Use a vetted library and algorithm, never a home-made scheme.
- Collected client data is encrypted whenever stored or moved, regardless of stealth goals.
- Keys are per engagement and never committed to a repository.

## Steps
1. State why the data or payload needs hiding (signature avoidance, client-data protection, both).
2. Choose where the key lives and who can derive it; record rotation and destruction.
3. Implement with the engineering crypto guidance.
4. List what a defender could see (entropy, decode-then-run, archive tools) and whether that is a test objective.
5. Destroy keys and data at engagement end per the data-handling terms.

## Decisions
- If the goal is only appearance → encoding may do, but call it that.
- If key delivery needs the network → note the added visible step.
- If unsure → grill the maintainer.
