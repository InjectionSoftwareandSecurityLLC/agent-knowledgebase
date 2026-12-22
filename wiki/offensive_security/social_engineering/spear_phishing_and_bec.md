---
title: Spear Phishing and Business Email Compromise
summary: What separates targeted phishing from a mass campaign, spearphishing via third-party services, and how business email compromise turns a compromised or impersonated account into a fraudulent wire transfer.
sensitivity: public
skills:
  - ../../../skills/offensive_security/social_engineering/craft_pretext/SKILL.md
  - ../../../skills/offensive_security/social_engineering/plan_phishing_campaign/SKILL.md
external: []
last_verified: 2026-12-12
---

# Spear Phishing and Business Email Compromise

> **In short:** Spear phishing is [phishing](phishing.md) aimed at "a specific individual, company, or industry" rather than a mass list.[^t1566] That focus buys the attacker a far better pretext, built on [OSINT](osint_for_social_engineering.md) about the one target. Business email compromise (BEC) is what spear phishing is for when the objective is money: impersonating or taking over a trusted account to redirect a payment.

## What targeting changes

A mass campaign's pretext has to work on strangers in bulk; a spear-phishing pretext only has to convince one person, so it can use real names, real projects, and a real relationship the OSINT phase turned up. MITRE ATT&CK describes the general case: "In spearphishing, a specific individual, company, or industry will be targeted by the adversary."[^t1566] The same precision that makes spear phishing effective also makes it harder to run at scale — each target needs its own pretext, researched and checked for consistency, which is the work covered in [influence and pretexting](influence_and_pretexting.md) and [OSINT for social engineering](osint_for_social_engineering.md).

## Spearphishing via service

One targeted variant moves the first contact off enterprise email entirely. ATT&CK's description: "adversaries send messages through various social media services, personal webmail, and other non-enterprise controlled services."[^t1566-003] The reasoning given: "These services are more likely to have a less-strict security policy than an enterprise."[^t1566-003] A common opening move uses a social pretext of its own: "Adversaries will create fake social media accounts and message employees for potential job opportunities."[^t1566-003] The payoff of building rapport first: "A common example is to build rapport with a target via social media, then send content to a personal webmail service that the target uses on their work computer. This allows an adversary to bypass some email restrictions on the work account, and the target is more likely to open the file since it's something they were expecting."[^t1566-003] If it doesn't land immediately, the channel stays open: "the adversary can continue normal communications and troubleshoot with the target on how to get it working."[^t1566-003]

This is also where a built persona ([influence and pretexting](influence_and_pretexting.md#personas)) earns its keep: a fake recruiter or vendor account needs enough history to survive the target glancing at its profile before replying.

## Business email compromise

BEC is spear phishing's financial-fraud form. MITRE ATT&CK's Financial Theft technique names it directly as one of the main paths to the objective: "Financial theft is the ultimate objective of several popular campaign types including extortion by ransomware, business email compromise (BEC) and fraud, 'pig butchering,' bank hacking, and exploiting cryptocurrency networks."[^t1657] The mechanism: "Adversaries may Compromise Accounts to conduct unauthorized transfers of funds. In the case of business email compromise or email fraud, an adversary may utilize Impersonation of a trusted entity. Once the social engineering is successful, victims can be deceived into sending money to financial accounts controlled by an adversary."[^t1657] ATT&CK also flags the knock-on exposure: "This creates the potential for multiple victims (i.e., compromised accounts as well as the ultimate monetary loss) in incidents involving financial theft."[^t1657] — the account owner whose identity was used is a victim too, separate from whoever actually sent the money.

Two pretexts cover most BEC scenarios an authorized engagement is asked to emulate:

- **Executive impersonation** — a message that appears to come from a real executive (spoofed address, lookalike domain, or an actually compromised account) asking finance or an assistant to make an urgent, confidential transfer.
- **Vendor/invoice redirection** — a message that appears to come from a known supplier, altering the bank details on an otherwise routine invoice. [Impersonation and in-person](impersonation_and_in_person.md) covers the same move carried out by phone instead of email.

Either way, BEC's defense is procedural rather than technical: a callback to a known-good number before any payment-detail change, which [awareness and defenses](awareness_and_defenses.md) covers in full.

## References

[^t1566]: MITRE ATT&CK, *Phishing*, Technique T1566, Enterprise. https://attack.mitre.org/techniques/T1566/ (accessed 2026-12-12).
[^t1566-003]: MITRE ATT&CK, *Phishing: Spearphishing via Service*, Sub-technique T1566.003, Enterprise. https://attack.mitre.org/techniques/T1566/003/ (accessed 2026-12-12).
[^t1657]: MITRE ATT&CK, *Financial Theft*, Technique T1657, Enterprise. https://attack.mitre.org/techniques/T1657/ (accessed 2026-12-12).
