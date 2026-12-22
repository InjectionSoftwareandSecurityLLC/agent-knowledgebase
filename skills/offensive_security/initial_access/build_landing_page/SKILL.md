---
name: build_landing_page
description: >
  Build the page a phishing or initial-access link resolves to: a plain
  placeholder page for click-tracking only, or a credential-capture page with
  a client-side and server-side handler. Use when a campaign or engagement
  needs a landing page of its own rather than a campaign platform's built-in
  default.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/initial_access/phishing_payloads_and_delivery.md
external: []
---

# Build Landing Page

**Use this when:** a link-based payload or a phishing campaign needs a page of its own — to measure clicks only, or to capture what a target submits — rather than relying on a campaign platform's default landing page.

## Rules
- Only against systems/people you are authorized in writing to test, within the agreed scope and rules of engagement ([work_within_scope](../../methodology/work_within_scope/SKILL.md)). Host the page only on the engagement's approved infrastructure.
- Decide what the page is for before writing it: click-tracking only (no form), or credential capture (needs both a client-side and a server-side handler — a page that only logs a click proves nothing about what a target would have typed).
- A credential-capture form must post to a server-side endpoint you control, never to the real target site, and never to the client's own address bar as a GET request — query-string parameters land in logs, browser history, and any proxy in the path. Use a `POST` body.
- Build data capture on both ends: a client-side handler that intercepts the form submit (`e.preventDefault()`, read the fields) and a server-side endpoint that reads the posted fields and writes them to the engagement's own log, not to the page's own output.
- Match the pretext's branding and wording; a generic, unbranded page undermines the campaign it's delivered through — see [craft_pretext](../../social_engineering/craft_pretext/SKILL.md).

## Steps
1. Start from a plain placeholder structure (a simple page, a nav bar if the pretext calls for one) rather than a bare blank page — it reads as a real, finished site rather than an unfinished one.
2. If the page is click-tracking only, stop here: no form, no capture logic. The click itself, via the campaign platform's own link tracking, is the data point.
3. If the page needs capture: add the form, wire its submit handler to intercept the event and read the fields, and send them as a `POST` to a server-side endpoint.
4. Write the server-side endpoint to read the posted fields and log them to a file or store the engagement controls, never echo them back into the page's own response.
5. Test the full round trip (submit → client intercept → POST → server log) against the engagement's own infrastructure before pointing any real link or campaign at it.
6. Hand the finished URL to the campaign platform's `URL` field (gophish) or lure configuration (Evilginx) — see [plan_phishing_campaign](../../social_engineering/plan_phishing_campaign/SKILL.md) and [build_phishing_infrastructure](../../social_engineering/build_phishing_infrastructure/SKILL.md).

## Decisions
- If the objective needs a session or MFA bypass rather than a logged password → a static page can't do it; use a reverse-proxy tool instead ([build_phishing_infrastructure](../../social_engineering/build_phishing_infrastructure/SKILL.md)).
- If the page is meant to closely mirror a real target page → see [build_phishing_infrastructure](../../social_engineering/build_phishing_infrastructure/SKILL.md#steps) for mirroring and redirecting a cloned form's action.
- If unsure → grill the maintainer.
