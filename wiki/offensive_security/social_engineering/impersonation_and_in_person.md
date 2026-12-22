---
title: Impersonation and In-Person Pretexting
summary: Impersonating a trusted person or role across channels, and the specific tradecraft of carrying that pretext face to face at a reception desk or badging point.
sensitivity: public
skills:
  - ../../../skills/offensive_security/social_engineering/craft_pretext/SKILL.md
external: []
last_verified: 2026-12-12
---

# Impersonation and In-Person Pretexting

> **In short:** Impersonation is the persuasion technique underneath nearly every channel in this subdomain: posing as a trusted person or role to borrow their credibility. MITRE ATT&CK tracks it as its own technique because it's reused across phishing, vishing, and BEC alike.[^t1684] In person, it adds a layer no email or call has: the target can see the impersonator, so appearance, props, and composure under a direct question carry as much weight as the story itself.

## Impersonation as its own technique

MITRE ATT&CK's Social Engineering: Impersonation sub-technique states it plainly: "Adversaries may impersonate a trusted person or organization in order to persuade and trick a target into performing some action on their behalf."[^t1684] It gives email as the common case: "For example, adversaries may communicate with victims (via Phishing for Information, Phishing, or Internal Spearphishing) while impersonating a known sender such as an executive, colleague, or third-party vendor. Established trust can then be leveraged to accomplish an adversary's ultimate goals, possibly against multiple victims."[^t1684] It calls out the financial-fraud case directly: "In many cases of business email compromise or email fraud campaigns, adversaries use impersonation to defraud victims -- deceiving them into sending money or divulging information that ultimately enables Financial Theft."[^t1684] — see [spear phishing and BEC](spear_phishing_and_bec.md). It also names urgency as the companion technique: "manipulative and persuasive language in email subject lines and body text such as payment, request, or urgent to push the victim to act quickly before malicious activity is detected."[^t1684]

ATT&CK is explicit that impersonation is built, not improvised: "Impersonation is typically preceded by reconnaissance techniques such as Gather Victim Identity Information and Gather Victim Org Information as well as acquiring infrastructure such as email domains (i.e. Domains) to substantiate their false identity."[^t1684] — the OSINT and persona work covered in [OSINT for social engineering](osint_for_social_engineering.md) and [influence and pretexting](influence_and_pretexting.md).

Real tracked campaigns show how varied the impersonated role can be: "APT38 has impersonated recruiters and venture capitalists to lure victims into connecting to malicious skills assessments or online business meetings,"[^t1684] "APT41 impersonated an employee at a video game developer company to send phishing emails,"[^t1684] and in a voice/text combination, "Scattered Spider impersonated legitimate IT personnel in phone calls and text messages either to direct victims to a credential harvesting site or getting victims to run commercial remote monitoring and management (RMM) tools."[^t1684]

The earlier CISA description of a social-engineering attack covers the same ground from the target's side of a face-to-face approach: "An attacker may seem unassuming and respectable, possibly claiming to be a new employee, repair person, or researcher and even offering credentials to support that identity."[^cisa]

## What's different about doing it in person

Every channel elsewhere in this subdomain is mediated by a screen or a phone line, which the impersonator can script and rehearse in advance with no one watching. In person, the target is also reading:

- **Appearance and props.** A badge, a uniform, a clipboard, a branded vehicle or vest — whatever an insider would be expected to have. These should match what [OSINT](osint_for_social_engineering.md) found about how the organization's real staff and vendors present, not a generic guess.
- **Confidence under a direct question.** Being asked who the contact is, or to show ID, needs an answer that comes immediately and doesn't change on a second asking.
- **Tailgating and social pressure at a door or desk.** Holding a door, arms full of boxes, or simply falling in behind someone badging through relies on a receptionist or employee not wanting to be the one who stops someone who looks legitimate.
- **A graceful way to disengage.** If the pretext is challenged, the trained response is to comply and leave rather than push harder — pushing back on a guard or receptionist who's doing their job correctly is also the clearest sign the engagement found a working control.

## Scope boundary with the physical subdomain

This article stops at the pretext and the conversation. Getting past a locked door, cloning a badge, or defeating an access-control system once the impersonation gets someone to the threshold is covered in the physical subdomain's [entry techniques and bypass](../physical/entry_techniques_and_bypass.md) and [badge and RFID cloning](../physical/badge_and_rfid_cloning.md) — not duplicated here. A reception or badging pretext is frequently the opening move of a physical engagement; coordinate the two with a single rules-of-engagement document so a receptionist who calls to verify isn't contacted by two different cover identities on the same day.

## References

[^t1684]: MITRE ATT&CK, *Social Engineering: Impersonation*, Sub-technique T1684.001, Enterprise. https://attack.mitre.org/techniques/T1684/001/ (accessed 2026-12-12).
[^cisa]: Cybersecurity and Infrastructure Security Agency, *Avoiding Social Engineering and Phishing Attacks*, CISA, 1 February 2021. https://www.cisa.gov/news-events/news/avoiding-social-engineering-and-phishing-attacks (accessed 2026-12-12).
