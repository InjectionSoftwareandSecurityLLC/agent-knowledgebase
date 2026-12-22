---
title: OSINT for Social Engineering
summary: What to gather about people and the organization before building a pretext, where it lives, and how MITRE ATT&CK categorizes the reconnaissance.
sensitivity: public
skills:
  - ../../../skills/offensive_security/social_engineering/develop_target_osint/SKILL.md
external: []
last_verified: 2026-12-12
---

# OSINT for Social Engineering

> **In short:** A pretext is only as good as the facts it's built on. Open-source intelligence for social engineering gathers two things — who the people are (identities, roles, habits) and how the organization works (structure, vendors, tempo) — from public sources, so the pretext contains a detail the target doesn't expect an outsider to have.

MITRE ATT&CK splits pre-engagement reconnaissance into gathering information about people and about the organization, and both feed directly into [influence and pretexting](influence_and_pretexting.md).

## Gathering identity information

ATT&CK's technique for this names what to look for: "personal data (ex: employee names, email addresses, security question responses, etc.) as well as sensitive details such as credentials or multi-factor authentication (MFA) configurations."[^t1589] It also names where this comes from without any interaction at all: "Information about victims may also be exposed to adversaries via online or other accessible data sets (ex: Social Media or Search Victim-Owned Websites)."[^t1589]

## Gathering organization information

The companion technique covers the organization itself: "the names of divisions/departments, specifics of business operations, as well as the roles and responsibilities of key employees,"[^t1591-roles] and separately "Identify Business Tempo" — when the organization is busy, slow, closing a quarter, or running a known process (open enrollment, an audit, a software rollout) that a pretext can ride along with.[^t1591-tempo]

## Where the information actually lives

ATT&CK's "Search Open Websites/Domains" technique breaks the public surface into three sources worth checking for every target:

- **Social media.** "Business announcements as well as information about the roles, locations, and interests of staff," gathered either passively or used to "create fake profiles/groups to entice victims into revealing specific information."[^t1593-1]
- **Search engines.** General web search across the organization's own domains and anything indexed about its people.[^t1593]
- **Code repositories.** "Commonly used programming languages and libraries as well as the names of employees," and sometimes more than intended: "accidentally leaked credentials or API keys."[^t1593-3] This is a frequent source of real org-chart and vendor detail for a pretext, since commit history and issue threads name people and systems directly.

## From intelligence to pretext

OSINT output becomes pretext material only when it answers questions a skeptical target would ask: who is my actual IT contact, what does our ticketing system look like, what vendor do we actually use for this. Keep the collected intelligence scoped to what the engagement's rules of engagement permit collecting and on whom; a pretext built from information outside the authorized target set is out of scope even if it's technically public. See [influence and pretexting](influence_and_pretexting.md) for turning this intelligence into a persona and a story, and the engagement's authorization-and-scope methodology for what's in bounds to collect.

## References

[^t1589]: MITRE ATT&CK, *Gather Victim Identity Information*, Technique T1589, Enterprise. https://attack.mitre.org/techniques/T1589/ (accessed 2026-12-12).
[^t1591-roles]: MITRE ATT&CK, *Gather Victim Org Information: Identify Roles*, Sub-technique T1591.004, Enterprise. https://attack.mitre.org/techniques/T1591/ (accessed 2026-12-12).
[^t1591-tempo]: MITRE ATT&CK, *Gather Victim Org Information: Identify Business Tempo*, Sub-technique T1591.003, Enterprise. https://attack.mitre.org/techniques/T1591/ (accessed 2026-12-12).
[^t1593]: MITRE ATT&CK, *Search Open Websites/Domains*, Technique T1593, Enterprise. https://attack.mitre.org/techniques/T1593/ (accessed 2026-12-12).
[^t1593-1]: MITRE ATT&CK, *Search Open Websites/Domains: Social Media*, Sub-technique T1593.001, Enterprise. https://attack.mitre.org/techniques/T1593/001/ (accessed 2026-12-12).
[^t1593-3]: MITRE ATT&CK, *Search Open Websites/Domains: Code Repositories*, Sub-technique T1593.003, Enterprise. https://attack.mitre.org/techniques/T1593/003/ (accessed 2026-12-12).
