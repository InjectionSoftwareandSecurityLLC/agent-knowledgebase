---
name: write_finding
description: >
  Write one finding for an authorized security engagement: title, rating,
  affected assets, preconditions, masked evidence, reproduction steps, impact,
  root cause, remediation and detection note. Use when turning a result from
  testing into an entry a client engineer can act on.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/reporting/writing_findings.md
  - ../../../../wiki/offensive_security/reporting/evidence_and_artifacts.md
external: []
---

# Write a Finding

**Use this when:** writing up a result from an engagement you were authorized in writing to conduct, within scope. Scope: any finding type (technical, social, physical, process). Client specifics stay in the engagement workspace.

## Rules
- A finding is a self-contained work order: a stranger can understand it, reproduce it and fix it.
- Title names the weakness and the place, not only the technique.
- Summary is two sentences: what is wrong, what an attacker gets.
- Separate demonstrated impact from possible impact; label speculation or drop it.
- Never put live secrets, personal data or card data in a finding. Mask in the source image and check the export.
- Remediation names the setting, the owner role and the check; give short-term, long-term and compensating options.
- Always give the root cause beside the instance. Root cause is never a patch.
- One finding per cause, many affected assets. Do not paste scanner output as a finding.
- Include whether it was detected.

## Steps
1. Confirm the result by hand (a scanner hit is a lead, not a finding). Re-run the steps from a clean state once.
2. Assign an ID and a title.
3. Rate it (use `rate_risk`); record method, inputs, and the worst realistic case assumed.
4. List affected assets and the preconditions: network position, role, access, physical presence, prior findings used.
5. Number the evidence exhibits (screenshots with context, trimmed command output, photos) with date and tester; mask; add to the manifest with a hash.
6. Write the reproduction steps, one action per step, usable by the client's engineer with their own test account.
7. Write impact (demonstrated, then possible), root cause, and remediation.
8. Write the detection note: alerted, logged only, missed; what would catch it.
9. Add references (CWE, vendor note, policy). Set status to Open.
10. Check: could the client fix and verify this without calling you?

## Decisions
- If a finding is a chain → rate the outcome, list component findings and their ratings.
- If it cannot be reproduced twice → say so and rate on what was shown, or hold it as an observation.
- If proving it needs real sensitive data → prove with the minimum (name, size, masked sample) per the rules of engagement.
- If it exposes immediate danger on a critical system → notify the agreed contact now.
- If unsure → grill the maintainer.
