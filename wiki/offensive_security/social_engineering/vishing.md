---
title: Vishing
summary: Voice phishing — callback phishing, spoofed caller ID, MFA-fatigue combinations, and what a vishing call is trying to extract or trigger.
sensitivity: public
skills:
  - ../../../skills/offensive_security/social_engineering/run_vishing/SKILL.md
external: []
last_verified: 2026-12-12
---

# Vishing

> **In short:** Vishing is phishing by phone. CISA calls it "the social engineering approach that leverages voice communication,"[^cisa] and it covers both a call that directly asks for information and a message that tells the target to call a number themselves. It leans hard on caller-ID spoofing and on the target's own sense of urgency, and it's frequently paired with MFA prompts.

## What a vishing call is for

MITRE ATT&CK splits vishing by what the call achieves. When the goal is access, it's **Spearphishing Voice** under Initial Access: "victims may receive phishing messages that instruct them to call a phone number where they are directed to visit a malicious URL, download malware," or "install adversary-accessible remote management tools (Remote Access Tools) onto their computer."[^t1566-004] When the goal is information rather than access, it's the Reconnaissance-phase sub-technique: "adversaries use phone calls to elicit sensitive information from victims. Known as voice phishing (or 'vishing'), these communications can be manually executed by adversaries, hired call centers, or even automated via robocalls."[^t1598-004] ATT&CK also names the inbound variant: "Victims may also receive phishing messages that direct them to call a phone number ('callback phishing') where the adversary attempts to collect confidential information."[^t1598-004]

Both forms draw on the same intelligence: "Adversaries may also use information from previous reconnaissance efforts (ex: Search Open Websites/Domains or Search Victim-Owned Websites) to tailor pretexts to be even more persuasive and believable for the victim."[^t1598-004] — see [OSINT for social engineering](osint_for_social_engineering.md).

## Spoofing and posing

CISA's description of why vishing works turns on the phone system itself: "VoIP easily allows caller identity (ID) to be spoofed, which can take advantage of the public's misplaced trust in the security of phone services, especially landline services."[^cisa] ATT&CK adds that spoofing is routinely paired with a role: "Voice phishers may spoof their phone number while also posing as a trusted entity, such as a business partner or technical support staff."[^t1598-004] In an authorized engagement, the posed role still has to clear the engagement's rules of engagement — impersonating a specific named individual, a regulator, or law enforcement is typically off-limits even where a generic role ("IT support", "a vendor") is in scope; confirm this before the first call.

## Vishing combined with MFA prompts

Spearphishing Voice's documented combination with multi-factor authentication is one of the clearest real-world patterns in the vishing sub-technique: "Adversaries may also combine voice phishing with Multi-Factor Authentication Request Generation in order to trick users into divulging MFA credentials or accepting authentication prompts."[^t1566-004] ATT&CK records two tracked campaigns doing exactly this —

- "During C0027, Scattered Spider impersonated legitimate IT personnel in phone calls to direct victims to download a remote monitoring and management (RMM) tool that would allow the adversary to remotely control their system."[^t1566-004]
- "Storm-1811 has initiated voice calls with victims posing as IT support to prompt users to download and execute scripts and other tools for initial access."[^t1566-004]

Both follow the same arc: pose as IT, create a reason to call, and walk the target through installing or approving something that gives the caller access, rather than asking for a password directly.

## Running an authorized vishing call

See [run_vishing](../../../skills/offensive_security/social_engineering/run_vishing/SKILL.md) for the procedure: scripted pretext, authorization and ROE check before dialing, and what gets logged from each call for the report.

## References

[^cisa]: Cybersecurity and Infrastructure Security Agency, *Avoiding Social Engineering and Phishing Attacks*, CISA, 1 February 2021. https://www.cisa.gov/news-events/news/avoiding-social-engineering-and-phishing-attacks (accessed 2026-12-12).
[^t1566-004]: MITRE ATT&CK, *Phishing: Spearphishing Voice*, Sub-technique T1566.004, Enterprise. https://attack.mitre.org/techniques/T1566/004/ (accessed 2026-12-12).
[^t1598-004]: MITRE ATT&CK, *Phishing for Information: Spearphishing Voice*, Sub-technique T1598.004, Enterprise. https://attack.mitre.org/techniques/T1598/004/ (accessed 2026-12-12).
