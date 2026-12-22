---
name: build_phishing_infrastructure
description: >
  Build the landing-page side of a phishing campaign: a credential-capture
  page, a cloned login page, or an Evilginx reverse-proxy phishlet for
  session/MFA bypass. Use when a campaign needs more than gophish's own
  built-in landing page.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/social_engineering/lures_and_payload_pretexts.md
  - ../../../../wiki/offensive_security/social_engineering/phishing.md
external: []
---

# Build Phishing Infrastructure

**Use this when:** a campaign's rules of engagement call for credential capture beyond gophish's own tracking, or for a session/MFA-bypass objective that a static landing page can't deliver.

## Rules
- Only against systems/people you are authorized in writing to test, within the agreed scope and rules of engagement ([work_within_scope](../../methodology/work_within_scope/SKILL.md)). Stand infrastructure up only inside the engagement's approved domains and hosting.
- For a credential-capture page, build data capture on both ends: a client-side handler that intercepts the form submit (`e.preventDefault()`, read the fields, send them to a collector you control) and a server-side endpoint that reads the posted fields — don't ship a cloned page whose form still posts to the real site.
- For session/MFA bypass, use a reverse-proxy tool (Evilginx) rather than a static clone; a static page cannot capture a live session cookie or complete an MFA challenge.
- Never point a capture destination at a shared or default credential; set a unique collector and destroy it with the engagement's infrastructure, not after.
- Treat anything captured as the client's data under the engagement's data-handling terms, same as [plan_phishing_campaign](../plan_phishing_campaign/SKILL.md).

## Steps
1. Decide the objective first: a logged credential (static page is enough) or a captured session/MFA bypass (needs a reverse proxy — see [Session hijack instead of credential capture](../../../../wiki/offensive_security/social_engineering/lures_and_payload_pretexts.md#session-hijack-instead-of-credential-capture)).
2. **Static credential-capture page:** start from a plain placeholder page, then adjust the real branding and wording to the pretext. Wire the form's client-side handler to post captured fields to your collector, and the server-side endpoint to log them.
3. **Cloned page:** mirror the real target page (`wget --mirror --convert-links --adjust-extension --page-requisites`, or a purpose-built cloning tool such as `goclone`) and redirect the cloned form's action to your capture endpoint — a mirror alone only looks right, it doesn't capture anything.
4. **Reverse-proxy / MFA bypass with Evilginx:** pick or write a phishlet. [A public phishlets repo](https://github.com/3ndG4me/phishlets) has worked examples, including Microsoft 365 with ADFS. Set its `proxy_hosts` to the domains being proxied, `credentials` to the POST fields to capture, and confirm `auth_tokens` covers what the target service needs for a captured session to be considered complete.
5. Create a lure for the phishlet and customize its hostname, path, and — if used — a redirector page before generating the per-target link that actually gets sent out.
6. Host a standalone static lure or decoy page on disposable infrastructure if the engagement calls for it; a static site host with a custom-domain `CNAME` is enough for a page with no server-side logic of its own.
7. Point the campaign's gophish `URL` field, or the Evilginx lure URL, at this infrastructure and hand off to [plan_phishing_campaign](../plan_phishing_campaign/SKILL.md).

## Decisions
- If the target uses MFA and the engagement's objective is to demonstrate MFA bypass → Evilginx, not a static clone.
- If the objective is only to measure who would submit credentials at all → a static capture page is sufficient and simpler to stand up and tear down.
- If a phishlet doesn't exist yet for the target service → write one from [the public phishlets repo](https://github.com/3ndG4me/phishlets)'s examples as a starting structure, and test it against a lab instance of the target service before using it live.
- If unsure → grill the maintainer.
