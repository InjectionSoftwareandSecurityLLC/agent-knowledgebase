---
name: plan_phishing_campaign
description: >
  Plan and run an authorized email phishing campaign with gophish — groups,
  template, landing page, sending profile, scheduling, and results. Use when
  an engagement's scope calls for an email phishing assessment.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/social_engineering/phishing.md
  - ../../../../wiki/offensive_security/social_engineering/spear_phishing_and_bec.md
  - ../../../../wiki/offensive_security/social_engineering/lures_and_payload_pretexts.md
external: []
---

# Plan Phishing Campaign

**Use this when:** the engagement's written scope and rules of engagement cover an email phishing assessment. Example platform: [gophish](https://github.com/gophish/gophish).

## Rules
- Only against recipients/domains named in the engagement's written scope ([work_within_scope](../../methodology/work_within_scope/SKILL.md)). Confirm the sending domain, the landing-page domain, and the SMTP source are all covered.
- Build the pretext first with [craft_pretext](../craft_pretext/SKILL.md); don't write the email before the pretext is settled.
- Agree with the client, before launch, on what happens with captured credentials (never reused, stored only as evidence, destroyed per the engagement's data-handling terms).
- Schedule the send to match the agreed window; gophish can spread a send over time rather than firing every email at once, which is also more realistic than a single burst.
- Export results (CSV and raw event stream) at campaign close, before anything in the gophish instance is torn down.

## Steps
1. Assemble the campaign's five pieces in gophish: Groups (the target list), Email Template, Landing Page, Sending Profile (SMTP config), and the campaign's URL (the address recipients will reach, reachable by them).
2. Set the Launch Date and, if spreading the send, the Send Emails By date.
3. Launch, then monitor the results screen for opens, clicks, and submissions as they come in.
4. If attachment tracking is in scope, template the tracking variable into the supported attachment types (Word, PowerPoint, Excel, plain text, HTML, calendar) rather than a link, per [phishing](../../../../wiki/offensive_security/social_engineering/phishing.md#running-a-campaign-on-a-platform).
5. On completion, mark the campaign Complete and export CSV results and the raw event stream for the report.
6. Debrief per the engagement's reporting process — see [write_report](../../reporting/write_report/SKILL.md) and [run_debrief](../../reporting/run_debrief/SKILL.md).

## Decisions
- If the landing page needs to capture credentials rather than just log a click → build it per [build_phishing_infrastructure](../build_phishing_infrastructure/SKILL.md).
- If the objective is session/MFA bypass rather than a credential log → the landing page should be an Evilginx phishlet, not a gophish static landing page; gophish still tracks the initial click.
- If a recipient reports the campaign to their security team mid-run → that's a successful defensive finding, not a problem; keep it, and credit it in the report.
- If unsure → grill the maintainer.
