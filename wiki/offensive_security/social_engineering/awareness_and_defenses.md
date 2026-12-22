---
title: Awareness and Defenses
summary: What a social-engineering engagement is actually testing for on the defending side, and what its report and debrief should teach the client to do differently.
sensitivity: public
skills: []
external: []
last_verified: 2026-12-12
---

# Awareness and Defenses

> **In short:** A social-engineering engagement isn't complete when the pretext works — it's complete when the client knows why it worked and what to change. CISA frames the human-facing defense as three steps — "Recognize," "Resist," "Delete"[^cisa-tips] — plus a verification habit that defeats almost every pretext in this subdomain: confirm out of band, through a channel the attacker doesn't control.

## What the engagement is measuring

Every channel covered elsewhere in this subdomain — [phishing](phishing.md), [spear phishing and BEC](spear_phishing_and_bec.md), [vishing](vishing.md), [smishing](smishing.md), [impersonation and in-person](impersonation_and_in_person.md) — is tested to answer the same questions: does a target notice, does a target report, and does the organization's process catch what the target misses. The findings that matter most to a client are rarely "person X clicked"; they're whether anyone reported it, how fast, and whether a second control (a callback policy, a finance sign-off step, a reception procedure) would have stopped the pretext even after it got past the first person.

## The recognize/resist/delete frame

CISA's public guidance for an individual recipient is a three-step habit:

1. **Recognize.** CISA's list of common signs includes "Urgent or emotionally appealing language, especially messages that claim dire consequences for not responding immediately," "Requests to send personal and financial information," "Untrusted shortened URLs," and "Incorrect email addresses or links, like amazan.com."[^cisa-tips] CISA also notes the signal has gotten harder to rely on: "A common sign used to be poor grammar or misspellings although in the era of artificial intelligence (AI) some emails will now have perfect grammar and spelling, so look out for the other signs."[^cisa-tips]
2. **Resist.** "If you suspect phishing, resist the temptation to click on links or attachments that seem too good to be true... Instead, report the phish to protect yourself and others."[^cisa-tips]
3. **Delete.** "Delete the message. Don't reply or click on any attachment or link, including any 'unsubscribe' link. Just delete."[^cisa-tips]

CISA's rule of thumb for a message that looks plausible rather than obviously fake: "if you think it could be real, don't click on any link or call any number in the message. Look up another way to contact the company or person directly," either from the organization's own verified website or by reaching the purported sender through a channel already known to be theirs — "if you get a strange message from your friend on Facebook, and you have their phone number, text or call them to ask if they sent the message."[^cisa-tips] This is the single control that breaks impersonation and BEC regardless of channel: verify through a path the pretext doesn't control.

## Organizational controls

CISA's broader guidance adds the process-level defenses a report should check for, beyond individual recognition: "Be suspicious of unsolicited phone calls, visits, or email messages from individuals asking about employees or other internal information. If an unknown individual claims to be from a legitimate organization, try to verify his or her identity directly with the company," and, "Do not provide personal information or information about your organization, including its structure or networks, unless you are certain of a person's authority to have the information."[^cisa-avoid] On the technical side of the same defense, CISA names "Enforce multifactor authentication (MFA)"[^cisa-avoid] as a baseline control — though [vishing](vishing.md) covers how MFA-fatigue tactics are specifically built to get around it, so MFA alone isn't sufficient against a determined pretext.

## Reporting culture

CISA's victim-response guidance doubles as the reporting behavior an organization wants to cultivate: "If you believe you might have revealed sensitive information about your organization, report it to the appropriate people within the organization, including network administrators. They can be alert for any suspicious or unusual activity."[^cisa-avoid] An engagement's debrief should credit (not punish) anyone who reported a suspicious contact, whether or not they also fell for it — a culture where reporting carries no penalty is what gets an organization early warning on a real attack, not just a clean click-rate number.

## What the report should carry

A social-engineering engagement's findings belong in the same structure as any other finding (risk, evidence, remediation), covered in [report structure](../reporting/report_structure.md) and [writing findings](../reporting/writing_findings.md), with one addition specific to this subdomain: identify which control actually stopped (or would have stopped) the pretext — individual recognition, a reporting habit, a callback policy, a receptionist's challenge — so the client's remediation effort goes to strengthening that control rather than only training on the specific lure used.

## References

[^cisa-tips]: Cybersecurity and Infrastructure Security Agency, *Recognize and Report Phishing*, CISA. https://www.cisa.gov/secure-our-world/recognize-and-report-phishing (accessed 2026-12-12).
[^cisa-avoid]: Cybersecurity and Infrastructure Security Agency, *Avoiding Social Engineering and Phishing Attacks*, CISA, 1 February 2021. https://www.cisa.gov/news-events/news/avoiding-social-engineering-and-phishing-attacks (accessed 2026-12-12).
