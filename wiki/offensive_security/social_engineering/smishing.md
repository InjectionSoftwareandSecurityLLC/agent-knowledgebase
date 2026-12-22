---
title: Smishing
summary: SMS-based phishing — why mobile phishing works differently from a desktop inbox, the smishing and quishing variants MITRE ATT&CK tracks, and the shortened-link problem they share.
sensitivity: public
skills:
  - ../../../skills/offensive_security/social_engineering/craft_pretext/SKILL.md
external: []
last_verified: 2026-12-12
---

# Smishing

> **In short:** Smishing is phishing delivered by text message. CISA describes it as a form of social engineering "that exploits SMS, or text, messages,"[^cisa] and MITRE ATT&CK tracks it as one of several mobile-specific phishing vectors, alongside QR-code phishing ("quishing"). Mobile delivery changes the pretext more than the technique: a short message on a small screen has far less room to look wrong.

## Why mobile phishing is its own case

MITRE ATT&CK's mobile phishing technique explains what's different about the platform, not just the channel: "Mobile devices are a particularly attractive target for adversaries executing phishing campaigns. Due to their smaller form factor than traditional desktop endpoints, users may not be able to notice minor differences between genuine and phishing websites."[^t1660] A full URL rarely displays cleanly on a phone, and a text message strips away most of the context (sender display name, logo, formatting) that a desktop email client shows. CISA makes the same point about the SMS-specific delivery: "Text messages can contain links to such things as webpages, email addresses or phone numbers that when clicked may automatically open a browser window or email message or dial a number. This integration of email, voice, text message, and web browser functionality increases the likelihood that users will fall victim to engineered malicious activity."[^cisa]

## Smishing and quishing as ATT&CK tracks them

ATT&CK's mobile phishing technique lists the vectors side by side:

- **SMS (smishing).** "Adversaries may send SMS messages (known as 'smishing') from compromised devices to potential targets to convince the target to, for example, install malware, navigate to a specific website, or enable certain insecure configurations on their device."[^t1660]
- **QR codes (quishing).** "Adversaries may use QR codes (known as 'quishing') to redirect users to a phishing website. For example, an adversary could replace a legitimate public QR Code with one that leads to a different destination, such as a phishing website. A malicious QR code could also be delivered via other means, such as SMS or email."[^t1660]

Both vectors are documented in use by tracked threat activity: "BITTER has delivered malicious applications to victims via shortened URLs distributed through SMS, WhatsApp, and various social media platforms,"[^t1660] and "FluBot has been distributed via malicious links in SMS messages."[^t1660]

## What a smishing message leans on

A smishing lure has to earn a click in roughly one sentence, so it concentrates on whichever pretext element travels best in that space: a shortened link (hiding the real destination entirely, which compounds the inability to see the real domain described above), a delivery-failure or account-lockout notice, or a two-factor code request. The influence levers are the same ones covered in [influence and pretexting](influence_and_pretexting.md) — urgency and a trusted appearance — compressed to fit.

## Scope notes for an authorized test

Sending SMS at scale, and delivering a QR code that a target scans with their own device, both typically need separate authorization from email phishing in the rules of engagement: confirm sender-ID/number sourcing, any telecom-carrier terms that apply, and the physical placement of a QR code (a desk, a poster, a flyer) are all covered before running either. See [lures and payload pretexts](lures_and_payload_pretexts.md) for building the message itself.

## References

[^cisa]: Cybersecurity and Infrastructure Security Agency, *Avoiding Social Engineering and Phishing Attacks*, CISA, 1 February 2021. https://www.cisa.gov/news-events/news/avoiding-social-engineering-and-phishing-attacks (accessed 2026-12-12).
[^t1660]: MITRE ATT&CK, *Phishing*, Technique T1660, Mobile. https://attack.mitre.org/techniques/T1660/ (accessed 2026-12-12).
