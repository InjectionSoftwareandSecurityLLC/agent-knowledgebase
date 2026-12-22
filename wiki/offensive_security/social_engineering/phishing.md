---
title: Phishing
summary: An email phishing campaign end to end — attachment and link delivery, the indicators a target should notice, and how a campaign platform tracks opens, clicks and captured credentials.
sensitivity: public
skills:
  - ../../../skills/offensive_security/social_engineering/plan_phishing_campaign/SKILL.md
  - ../../../skills/offensive_security/social_engineering/build_phishing_infrastructure/SKILL.md
external: []
last_verified: 2026-12-12
---

# Phishing

> **In short:** Phishing is "electronically delivered social engineering" sent by email,[^t1566] carrying either a malicious attachment or a malicious link. An authorized phishing assessment runs a real campaign — crafted email, landing page, tracked clicks and captures — against a scoped group, to measure what a target organization's people and controls actually catch.

Phishing can be broad (one lure to many recipients) or targeted; targeted phishing and the business-email-compromise variant get their own article, [spear phishing and BEC](spear_phishing_and_bec.md). This article covers the mechanics common to any email phishing campaign: how MITRE ATT&CK categorizes delivery, what a target is meant to notice, and how a campaign platform like gophish runs and measures one.

## Delivery: attachment or link

MITRE ATT&CK splits email phishing into two sub-techniques by payload:

- **Spearphishing attachment.** "Adversaries attach a file to the spearphishing email and usually rely upon User Execution to gain execution."[^t1566-001] The email text does the persuading: "The text of the spearphishing email usually tries to give a plausible reason why the file should be opened, and may explain how to bypass system protections in order to do so."[^t1566-001] Extensions and icons are frequently manipulated "in order to make attached executables appear to be document files."[^t1566-001]
- **Spearphishing link.** "The malicious emails contain links." The links "will be accompanied by social engineering text and require the user to actively click or copy and paste a URL into a browser, leveraging User Execution."[^t1566-002] ATT&CK also notes IDN homograph attacks (lookalike Unicode domains) and URL-schema tricks such as `hxxp://google.com@1157586937`, where everything before the `@` is discarded by the browser.[^t1566-002] The same sub-technique covers **consent phishing** (an OAuth consent prompt that grants the attacker's app a token instead of harvesting a password) and **device-code phishing** (the target enters a real device-authorization code on an attacker-controlled page).[^t1566-002]

Both rely on the target taking an action — opening, clicking, authorizing — which is why ATT&CK classes the follow-through as [User Execution](https://attack.mitre.org/techniques/T1204/001/) rather than something the email alone accomplishes.

## What the target is supposed to notice

CISA's indicator list is the same list a campaign's pretext has to defeat:

- **Suspicious sender's address.** "Cybercriminals often use an email address that closely resembles one from a reputable company by altering or omitting a few characters."[^cisa-tips]
- **Generic greetings and signature.** "A trusted organization will normally address you by name and provide their contact information."[^cisa-tips]
- **Spoofed hyperlinks and websites.** "Malicious websites may look identical to a legitimate site, but the URL may use a variation in spelling or a different domain (e.g., .com vs. .net)."[^cisa-tips] CISA adds that "cybercriminals may use a URL shortening service to hide the true destination of the link."[^cisa-tips]
- **Suspicious attachments.** "An unsolicited email requesting a user download and open an attachment is a common delivery mechanism for malware."[^cisa-tips]
- **Urgent or emotionally appealing language.** CISA's phrasing: "especially messages that claim dire consequences for not responding immediately."[^cisa-tips2]

A well-run assessment campaign is judged by how well it avoids tripping these, and a well-run awareness program ([awareness and defenses](awareness_and_defenses.md)) is judged by whether its people catch them anyway.

## Running a campaign on a platform

Gophish is a widely used open-source campaign platform; it's the example used in [plan_phishing_campaign](../../../skills/offensive_security/social_engineering/plan_phishing_campaign/SKILL.md). Its own documentation describes the shape of a campaign: "Gophish is centered around launching campaigns. This involves sending emails to one or more groups and monitoring for opened emails, clicked links, or submitted credentials."[^gp-campaigns] Launching one requires assembling the pieces documented separately:

- **Groups** — the target list.[^gp-groups]
- **Email Template** — "the email that is sent to campaign recipients."[^gp-campaigns]
- **Landing Page** — "the HTML that is returned when a recipient clicks the link in the email template."[^gp-campaigns]
- **Sending Profile** — "the SMTP configuration to use when sending emails."[^gp-campaigns]
- **URL** — "a URL or IP address that points to the Gophish phishing server and is reachable by the recipient," which populates the `{{.URL}}` template value.[^gp-campaigns]

Gophish can spread a send over time rather than firing every email at once: setting a "Send Emails By" date, separate from the launch date, "tells Gophish to spread emails evenly between the launch date and this date."[^gp-campaigns] It tracks results per recipient: "Gophish also records information about the device that clicked the link or submitted data," parsed from the user-agent string, and if the landing page has credential capture enabled, "Gophish displays the credentials in the results pane."[^gp-campaigns] Results export as CSV with per-target status, and a raw event stream for the full timeline.[^gp-campaigns]

Gophish can also track whether an attachment itself was opened, separately from any link click, by embedding the tracking variable in the document as a linked image. Its documentation explains the mechanism for Office documents: "When the document is opened Word/Excel/PowerPoint will try load the image, thereby reaching out to the gophish server and marking the document as opened."[^gp-attach] A second, separate technique tracks whether a user went on to enable macros, by placing the templated URL in a text box and having macro code running on `AutoOpen`/`Workbook_Open` read that text box and follow the link.[^gp-attach] Supported attachment types are Word (`.docx`/`.docm`), PowerPoint (`.pptx`), Excel (`.xlsx`/`.xlsm`), plain text, HTML, and calendar (`.ics`) files.[^gp-attach]

## Where this leads

The landing page a link points to, and how it captures what the target submits, is [build_phishing_infrastructure](../../../skills/offensive_security/social_engineering/build_phishing_infrastructure/SKILL.md) and [lures and payload pretexts](lures_and_payload_pretexts.md). The campaign itself is planned and authorized under the engagement's rules of engagement before any email goes out — see [influence and pretexting](influence_and_pretexting.md) for the pretext work that precedes it.

## References

[^t1566]: MITRE ATT&CK, *Phishing*, Technique T1566, Enterprise. https://attack.mitre.org/techniques/T1566/ (accessed 2026-12-12).
[^t1566-001]: MITRE ATT&CK, *Phishing: Spearphishing Attachment*, Sub-technique T1566.001, Enterprise. https://attack.mitre.org/techniques/T1566/001/ (accessed 2026-12-12).
[^t1566-002]: MITRE ATT&CK, *Phishing: Spearphishing Link*, Sub-technique T1566.002, Enterprise. https://attack.mitre.org/techniques/T1566/002/ (accessed 2026-12-12).
[^cisa-tips]: Cybersecurity and Infrastructure Security Agency, *Avoiding Social Engineering and Phishing Attacks*, CISA, 1 February 2021. https://www.cisa.gov/news-events/news/avoiding-social-engineering-and-phishing-attacks (accessed 2026-12-12).
[^cisa-tips2]: Cybersecurity and Infrastructure Security Agency, *Recognize and Report Phishing*, CISA. https://www.cisa.gov/secure-our-world/recognize-and-report-phishing (accessed 2026-12-12).
[^gp-campaigns]: Gophish, *Campaigns*, Gophish User Guide. https://docs.getgophish.com/user-guide/documentation/campaigns (accessed 2026-12-12).
[^gp-groups]: Gophish, *Groups*, Gophish User Guide. https://docs.getgophish.com/user-guide/documentation/groups.md (accessed 2026-12-12).
[^gp-attach]: Gophish, *Attachment Tracking*, Gophish User Guide. https://docs.getgophish.com/user-guide/documentation/attachments.md (accessed 2026-12-12).
