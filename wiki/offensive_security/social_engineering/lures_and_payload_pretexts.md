---
title: Lures and Payload Pretexts
summary: How a pretext is paired with what it's actually asking the target to open, click, or hand over — attachment and link payloads, cloned login pages, and disposable hosting for them.
sensitivity: public
skills:
  - ../../../skills/offensive_security/social_engineering/build_phishing_infrastructure/SKILL.md
  - ../../../skills/offensive_security/social_engineering/plan_phishing_campaign/SKILL.md
external: []
last_verified: 2026-12-12
---

# Lures and Payload Pretexts

> **In short:** A lure is the specific thing a target is asked to do — open this file, click this link, scan this code — and the pretext is why doing it seems reasonable. The two have to match the payload mechanics exactly: what the target clicks determines what MITRE ATT&CK classes as the execution step,[^t1204] and what the target lands on (a credential-capture page, a cloned login, a document with a macro) determines what the engagement actually collects.

## The link from pretext to execution

MITRE ATT&CK's "Malicious Link" sub-technique names the dependency directly: "An adversary may rely upon a user clicking a malicious link in order to gain execution. Users may be subjected to social engineering to get them to click on a link that will lead to code execution. This user action will typically be observed as follow-on behavior from Spearphishing Link."[^t1204] The pretext ([influence and pretexting](influence_and_pretexting.md)) is what gets the click; everything after the click is the payload's problem, not the pretext's.

The same split applies to [phishing](phishing.md)'s two delivery mechanisms: an attachment lure needs "a plausible reason why the file should be opened,"[^t1566-001] where a link lure needs the destination to look right for exactly as long as it takes the target to type in a username and password.[^t1566-002]

## Building the destination: landing pages and data capture

For an engagement that needs a credential-capture page rather than a full session hijack, the simplest form is a login-style form whose submission is captured instead of forwarded to the real service. Course material on this exact pattern shows both halves of the capture:

- **Client-side capture in JavaScript**, which intercepts the form submission before it goes anywhere: the handler calls `e.preventDefault()`, reads the field values, and either logs them or sends them to a listener the operator controls.
- **Server-side capture**, where a simple server-side script reads the posted fields directly: a minimal case checks for a POST request and reads the submitted fields off it.

Either approach needs a destination for what it captures — a log file, a flat file, or (in the fuller course example) a small database table set up specifically to hold submitted credentials — and both need the real top layer (branding, wording, Bootstrap/CSS) adjusted to the target rather than left as a generic placeholder; a working proof-of-concept often starts from a plain "Hello World" shell before the real campaign dresses it. The same pattern, with a captive-portal framing instead of a standalone page, is what the `initial_access` subdomain's rogue-Wi-Fi work builds on; coordinate rather than duplicate when an engagement touches both.

## Cloning a real login page

Rather than building a page from scratch, a common approach mirrors the real target site and serves the copy. Course notes for this record the plain command-line form: `wget --mirror --convert-links --adjust-extension --page-requisites` against the real login page, which pulls down the page and its assets and rewrites links to work from the mirrored copy. Purpose-built cloning tools (e.g. `goclone`) automate the same idea. Either way, a cloned page still needs its login form's action point redirected to the operator's capture code above — a straight mirror alone only looks right, it doesn't capture anything.

## Disposable hosting for a lure

A landing page doesn't need dedicated infrastructure to go live. Static hosting meant for ordinary websites — GitHub Pages is one example — serves plain HTML/JS for free under a project's own subdomain, and a `CNAME` file lets that same static content answer on a custom domain registered for the engagement instead of the host's default one. This is a cheap way to stand up a short-lived page for a single campaign; it has no server-side capability of its own, so any data capture on it has to be client-side (JavaScript posting to a separate collector) or the page has to hand off to infrastructure that does run server-side code.

## Session hijack instead of credential capture

Where the objective is bypassing MFA rather than just harvesting a password, the lure's destination is a reverse-proxy phishing page instead of a static clone. Evilginx and its phishlets are the tool and format behind this approach, and [a public phishlets repo](https://github.com/3ndG4me/phishlets) collects worked phishlet examples (including a Microsoft 365 with ADFS phishlet). A phishlet is a YAML file with a few key sections:

- **`proxy_hosts`** — the section that "describes all subdomains and domains that Evilginx will handle for proxying the traffic between the visitor and legitimate host."[^phishlet-format] This is what makes the technique a true man-in-the-middle rather than a clone: the visitor's browser talks to the phishing domain, which transparently relays to and from the real site.
- **`credentials`** — "the section were you specify which POST arguments should be captured and which of them are user credentials."[^phishlet-format]
- **`auth_tokens`** — "[d]efines tokens to capture in transmitted proxied request or response... When all tokens are retrieved the authentication session is considered to be fully captured and a phishing attack is considered a success."[^phishlet-format] Because the proxy relays a real login against the real site, a captured session token already reflects a completed MFA challenge — this is what distinguishes the technique from a static credential-capture page, which can only ever capture what the target typed, not a live, already-authenticated session.

What's actually sent to a target is a **lure**, not the phishlet itself: Evilginx's documentation describes lures as "essentially pre-generated phishing links, which you will be sending out on your engagements."[^lures] A lure is created against a specific phishlet and can be customized per-target — hostname, URL path, a redirector page shown before the proxied login, and OpenGraph preview metadata for how the link previews when shared in a messenger — all before the per-target link is generated and sent.

See [build_phishing_infrastructure](../../../skills/offensive_security/social_engineering/build_phishing_infrastructure/SKILL.md) for the procedure, and [phishing](phishing.md) for how gophish tracks whichever kind of landing page is used.

## References

[^t1204]: MITRE ATT&CK, *User Execution: Malicious Link*, Sub-technique T1204.001, Enterprise. https://attack.mitre.org/techniques/T1204/001/ (accessed 2026-12-12).
[^t1566-001]: MITRE ATT&CK, *Phishing: Spearphishing Attachment*, Sub-technique T1566.001, Enterprise. https://attack.mitre.org/techniques/T1566/001/ (accessed 2026-12-12).
[^t1566-002]: MITRE ATT&CK, *Phishing: Spearphishing Link*, Sub-technique T1566.002, Enterprise. https://attack.mitre.org/techniques/T1566/002/ (accessed 2026-12-12).
[^phishlet-format]: kgretzky, *Phishlet Format (v3.0.0)*, Evilginx Documentation. https://help.evilginx.com/community/phishlet-format (accessed 2026-12-12).
[^lures]: kgretzky, *Lures*, Evilginx Documentation. https://help.evilginx.com/community/guides/lures (accessed 2026-12-12).
