---
title: Physical Safety and Legal
summary: What a physical assessment's authorization needs to cover, who has to sign it, why law-enforcement deconfliction matters, and the real incident that shows what happens when it's skipped — framed jurisdiction-neutral.
sensitivity: public
skills:
  - ../../../skills/offensive_security/physical/plan_physical_assessment/SKILL.md
  - ../../../skills/offensive_security/physical/attempt_covert_entry/SKILL.md
external:
  - path: ../../../wiki/offensive_security/methodology/README.md
    by: author
    summary: >
      The engagement-wide authorization, scope and rules-of-engagement model this page's
      physical-specific requirements (every legal occupant, law-enforcement deconfliction) extend.
last_verified: 2026-12-12
---

# Physical Safety and Legal

> **In short:** A physical assessment's authorization has to name every party with legal control over the premises, not just the client who hired the firm — a client can authorize testing of their own operations but cannot authorize testing of a building, or a police response, they don't control. The 2019 arrest of two Coalfire testers at an Iowa courthouse is the standing lesson in why that distinction is not academic.

This page states the physical subdomain's version of the knowledgebase's authorization gate: act only against premises and people a client has authorized in writing, within agreed scope and dates, and never where that authorization doesn't reach. What makes physical work different from a technical test is that "the premises" often belongs to more than one legal party, and "authorization" has to be checked against each of them before anyone sets foot on-site.

## What the authorization document needs

TrustedSec, which publishes a template for exactly this document, lays out its own guidance on what the authorization — and the document carrying it — needs, so it can be produced on the spot if a tester is challenged:[^trustedsec]

- **The right signatory.** "An officer of the company should sign the document as they typically have authority to conduct such testing" — a director or someone in IT or security often does not have the standing to authorize a physical intrusion test, even if they commissioned the engagement.[^trustedsec]
- **Facility ownership, checked explicitly.** "Ensure that the authorizing party owns the facility that you are conducting the assessment on. If it is a shared building, you will need to ensure that the customer contacts and notifies the building owner and also signs authorization to conduct the work."[^trustedsec] A tenant's authorization covers the tenant's space; it does not reach a landlord, a shared lobby, or a building's own security contractor.
- **Explicit scope on technique.** "Clearly outline the scope of what is acceptable and what is not, for example — lockpicking, physical damage, social engineering, and more."[^trustedsec]
- **Time windows, honored strictly.** "When conducting a physical penetration test, if there are hour windows to conduct them, ensure that you stay within the confines of these hours."[^trustedsec]
- **Law-enforcement awareness.** TrustedSec advises to "consider notifying law enforcement ahead of time if acceptable by the customer," and to verify every contact on the letter before the assessment starts.[^trustedsec]

## When authorization was not enough

In September 2019, two Coalfire testers, Gary De Mercurio and Justin Wynn, were arrested while conducting a pen test authorized by Iowa's State Court Administration at a courthouse in Dallas County — and held by the county Sheriff's office, which had its own jurisdiction over the building and was not the authorizing party.[^dr] The testers' own account of the moment makes the jurisdictional gap explicit: when the Sheriff challenged them — "Don't you know that the county owns this building?" — their answer was "we were hired by the state. We naturally assumed that the state and the court had jurisdiction over a courthouse."[^dr] The authorization they carried was real and signed by a legitimate state authority; it simply didn't reach the party that actually controlled the physical premises on the day of the test.

The lesson generalizes past this one incident: a letter is only as good as the authority of the signatory *over the specific location and the specific response (including law enforcement) the test will touch*. Verifying who legally controls a building — and, separately, who would respond if someone called the police on the testers — is part of scoping the engagement, not an afterthought to carrying a signed page.

## Framing legality without naming a jurisdiction

Criminal exposure for anything in this subdomain — trespass, possession of entry tools, unauthorized access — is governed by local law, which varies by country and by state or province, and this knowledgebase does not try to summarize it. The durable, jurisdiction-neutral version of the rule is:

1. **Written authorization**, from a signatory who actually holds authority over the premises and the people being tested.
2. **A defined scope**: which techniques, which locations, which time windows, what's explicitly off-limits.
3. **Rules of engagement**: how to identify yourself if challenged, who to call, how fast, and what ends the engagement.
4. **Deconfliction**: making sure anyone who might respond to the activity (security staff, a building's own guards, local police where the client has agreed to notify them) either knows in advance or has a verifiable contact who can confirm the engagement in real time.

Where any of these four is missing or unclear for a given location, [plan_physical_assessment](../../../skills/offensive_security/physical/plan_physical_assessment/SKILL.md) and [attempt_covert_entry](../../../skills/offensive_security/physical/attempt_covert_entry/SKILL.md) both require stopping and resolving it before acting — not proceeding on the assumption that the client's authorization covers it.

## References

[^trustedsec]: TrustedSec, *Physical Security Assessment Documentation*. https://www.trustedsec.com/tools/physical-security-assessment-documentation/ (accessed 2026-12-12).
[^dr]: Becky Bracken and Kelly Jackson Higgins, *Cybersecurity Pen-Test Arrests: 5 Years Later*, Dark Reading (podcast transcript), featuring Gary De Mercurio and Justin Wynn. https://www.darkreading.com/vulnerabilities-threats/dark-reading-confidential-pen-test-arrests-five-years-later (accessed 2026-12-12).
