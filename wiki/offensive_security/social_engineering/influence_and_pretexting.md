---
title: Influence and Pretexting
summary: What social engineering is, how an attacker builds a pretext and a persona to carry it, and why the technique works on people rather than systems.
sensitivity: public
skills:
  - ../../../skills/offensive_security/social_engineering/craft_pretext/SKILL.md
  - ../../../skills/offensive_security/social_engineering/develop_target_osint/SKILL.md
external: []
last_verified: 2026-12-12
---

# Influence and Pretexting

> **In short:** Social engineering gets a person, not a system, to do something the attacker needs. NIST defines it as "the act of deceiving an individual into revealing sensitive information, obtaining unauthorized access, or committing fraud by associating with the individual to gain confidence and trust."[^nist] The pretext is the cover story that earns that trust; the persona is the identity the pretext is told from. Every channel covered elsewhere in this subdomain — phishing, vishing, smishing, in-person impersonation — is the same pretext delivered differently.

Social engineering is the oldest initial-access technique there is, because it targets a decision a person makes, not a flaw in code. An authorized engagement runs it the same way a real adversary would, under a written scope and only against people and systems the client has agreed to, so the client learns where its human controls actually hold.

## What makes a pretext work

CISA's description of a social-engineering attack gives the shape of it plainly: "an attacker uses human interaction (social skills) to obtain or compromise information about an organization or its computer systems. An attacker may seem unassuming and respectable, possibly claiming to be a new employee, repair person, or researcher and even offering credentials to support that identity."[^cisa] The same description names the technique that makes a weak pretext strong: "If an attacker is not able to gather enough information from one source, he or she may contact another source within the same organization and rely on the information from the first source to add to his or her credibility."[^cisa] Each contact's answer becomes the next contact's proof.

A pretext needs three things to survive contact with a skeptical target:

- **A plausible reason to be there or to ask.** It should match something the target already expects to happen (a new hire needing a badge, a vendor following up on an open ticket, an auditor confirming a policy).
- **A detail only an insider would usually know.** Sourced from [OSINT](osint_for_social_engineering.md), not invented: a real manager's name, a real project codename, a real ticketing system.
- **An answer ready for the obvious pushback.** A target who asks to call back, or asks who the approacher's manager is, should get an answer that's already rehearsed and consistent.

## Personas

Where a pretext is the story, a persona is the identity it's told from, and MITRE ATT&CK's resource-development technique for it applies to social engineering as much as to online cover: "Adversaries can create accounts that can be used to build a persona to further operations. Persona development consists of the development of public information, presence, history and appropriate affiliations."[^t1585] The technique goes on: "For operations incorporating social engineering, the utilization of an online persona may be important. These personas may be fictitious or impersonate real people. The persona may exist on a single site or across multiple sites (ex: Facebook, LinkedIn, Twitter, Google, GitHub, Docker Hub, etc.). Establishing a persona may require development of additional documentation to make them seem real. This could include filling out profile information, developing social networks, or incorporating photos."[^t1585]

In an authorized engagement, that same build-out is scaled to the pretext: a vendor persona might need only a plausible company name and a working callback number; a long-running BEC-style persona ([spear phishing and BEC](spear_phishing_and_bec.md)) needs a consistent history, because the target has time to check it.

## The influence levers a pretext leans on

Across the channels in this subdomain, the same few levers recur, named directly in the sources below:

- **Authority** — posing as IT, a vendor, an auditor, or law enforcement so the target defers rather than verifies.
- **Urgency and fear** — "messages that claim dire consequences for not responding immediately," which CISA lists as the first warning sign of phishing.[^cisa-tips]
- **Trust transfer** — using one contact's answer to sound credible to the next, as above.[^cisa]
- **Context exploitation** — timing the approach to something already happening. CISA notes that "Attackers often take advantage of current events and certain times of the year," naming natural disasters, epidemics and health scares, economic concerns such as tax season, major elections, and holidays as recurring examples.[^cisa]
- **A trusted appearance** — "requests to send personal and financial information," "untrusted shortened URLs," and "incorrect email addresses or links, like amazan.com" are the visible residue of a persona that didn't quite hold up.[^cisa-tips]

Each channel article explains how a lever is delivered: email in [phishing](phishing.md), voice in [vishing](vishing.md), SMS in [smishing](smishing.md), face-to-face in [impersonation and in-person](impersonation_and_in_person.md).

## Where this fits the engagement

A pretext is built from target intelligence, not guesswork: see [OSINT for social engineering](osint_for_social_engineering.md) for how that intelligence is gathered, and [lures and payload pretexts](lures_and_payload_pretexts.md) for how the pretext is paired with whatever the engagement needs the target to open, click, or hand over. What the client's people and process should catch, and how the engagement reports it, is [awareness and defenses](awareness_and_defenses.md).

## References

[^nist]: NIST SP 800-115, *under* "social engineering", NIST Computer Security Resource Center Glossary. https://csrc.nist.gov/glossary/term/social_engineering (accessed 2026-12-12).
[^cisa]: Cybersecurity and Infrastructure Security Agency, *Avoiding Social Engineering and Phishing Attacks*, CISA, 1 February 2021. https://www.cisa.gov/news-events/news/avoiding-social-engineering-and-phishing-attacks (accessed 2026-12-12).
[^cisa-tips]: Cybersecurity and Infrastructure Security Agency, *Recognize and Report Phishing*, CISA. https://www.cisa.gov/secure-our-world/recognize-and-report-phishing (accessed 2026-12-12).
[^t1585]: MITRE ATT&CK, *Establish Accounts*, Technique T1585, Enterprise. https://attack.mitre.org/techniques/T1585/ (accessed 2026-12-12).
