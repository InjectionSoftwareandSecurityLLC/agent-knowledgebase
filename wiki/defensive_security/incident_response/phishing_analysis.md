---
title: Phishing Email Analysis
summary: "How to triage a suspicious email safely without detonating links or attachments: reading RFC 5322 and Authentication-Results headers, extracting URLs offline, using urlscan.io, VirusTotal and PhishTool without leaking tokens or PII, and scoping who else was targeted."
sensitivity: public
skills:
  - ../../../skills/defensive_security/incident_response/analyze_phishing_email/SKILL.md
external: []
last_verified: "2026-12-21"
---

# Phishing Email Analysis

> **In short:** Inspect a suspect email as plain text (an `.eml` export) with remote content disabled, read `Received` headers bottom-to-top up to your own mail gateway, verify `Authentication-Results`, and extract URLs and attachment hashes locally before touching any online lookup. Never submit an email with live login tokens, password-reset URLs, or customer data to a public scanner—and use `Private` visibility on urlscan.io when a URL must be rendered remotely.

Phishing is the fastest path from an inbox to an account compromise, and a hasty responder can make it worse—either by clicking a live tracking or reset link, opening a malicious attachment on a daily workstation, or uploading a confidential email to a public threat-intelligence service. This article covers the manual and tool-assisted triage workflow for defenders. Defending your own domain against spoofing with SPF, DKIM, and DMARC is covered in [protect_email_domain](../../../skills/defensive_security/network_defense/protect_email_domain/SKILL.md).

## Safe handling first

Never inspect a suspect message by forwarding it inside HTML mail or opening attachments on your host OS.

- **Export raw source:** Save the message as a raw `.eml` file (RFC 5322 format) or view original message source in your mail client.
- **Disable remote content:** Loading remote images leaks your IP address, user agent, and the fact that the target opened the mail via tracking pixels. In Thunderbird or another offline viewer, keep remote content blocked and render as plain text.
- **Defang indicators:** Replace `https://` with `hxxps://` and `.` with `[.]` before pasting suspicious URLs or domains into chat, tickets, or notes so nobody clicks them accidentally.

## Reading the headers

An email header is split into what your mail server stamped on arrival and what the sender's client or relay wrote.

### Trace headers (`Received` and `Return-Path`)

RFC 5321 requires SMTP servers to prepend `Received` lines and forbids altering or reordering existing ones.[^rfc5321] As a result, the delivery path reads **bottom-to-top**: the bottom `Received` line claims to be the originating hop, and the top `Received` line is your own mail exchanger (MX). Because an attacker can prepend forged `Received` lines before handing the message to the internet, trust only the `Received` headers added by servers inside your own trust boundary and the external IP that directly connected to your edge MX.

`Return-Path` (defined in RFC 5322) records the SMTP envelope sender address used for bounces.[^rfc5322] Look closely when `Return-Path`, the visible `From` address, and `Reply-To` disagree: legitimate mailing lists often use a separate bounce domain in `Return-Path`, whereas a display-name spoof or a `Reply-To` pointing at a webmail domain is a classic business-email-compromise lure.

### Authentication results (SPF, DKIM, DMARC)

RFC 8601 defines the `Authentication-Results` header field to record the outcome of checks such as SPF (RFC 7208), DKIM, and DMARC (RFC 9989, which obsoleted RFC 7489).[^rfc8601][^rfc7208][^rfc9989] Because a sender could include a fake `Authentication-Results: spf=pass` header before delivery, RFC 8601 requires a conforming border MTA to delete any existing instance claiming to come from within its own trust boundary.[^rfc8601] Always check that the authenticating server identifier (`authserv-id`) at the start of `Authentication-Results` belongs to your own mail provider.

Passing SPF, DKIM, and DMARC does **not** prove an email is benign: an attacker who registers a lookalike domain (`examp1e.com` or IDN punycode `xn--...`) and publishes valid SPF, DKIM, and DMARC records for it will pass every authentication check. Check whether the authenticated domain actually matches the organization it claims to represent, and check domain age and certificate transparency logs before trusting it.

## Extracting headers and URLs offline

You can parse headers, decode MIME parts, and extract defanged URLs locally with Python's standard library (`email`) or a local copy of **CyberChef** (Apache-2.0, GCHQ).[^cyberchef] CyberChef runs in the browser and never sends input to a web server; for strict isolation, download a release bundle (`v11.7.0` as of 2026-12) and open it locally.[^cyberchef][^cyberchef-repo]

The script below parses an `.eml` payload safely without touching the network or writing attachments to disk:

<!-- check: run -->
```python
import email
from email import policy
import hashlib
import re

RAW_EML = b"""From: "IT Support" <support@examp1e.com>
Reply-To: helpdesk-verify@mail-example.test
Return-Path: <bounce@mailer.examp1e.com>
Authentication-Results: mx.ourcompany.example; spf=pass smtp.mailfrom=mailer.examp1e.com; dkim=pass header.d=examp1e.com; dmarc=pass
Received: from mail.examp1e.com (198.51.100.42) by mx.ourcompany.example with ESMTPS; Mon, 21 Dec 2026 10:15:00 +0000
Subject: Action required: SSO session expiring
MIME-Version: 1.0
Content-Type: text/plain; charset="utf-8"

Your session expires today. Sign in at https://login.examp1e.com/auth?t=abc to keep access.
"""

msg = email.message_from_bytes(RAW_EML, policy=policy.default)
for hdr in ("From", "Reply-To", "Return-Path", "Subject", "Authentication-Results"):
    print(f"{hdr}: {msg.get(hdr)}")
print("Top Received:", msg.get_all("Received", [])[0])

urls = set()
for part in msg.walk():
    if part.get_content_maintype() == "multipart":
        continue
    if part.get_filename():
        data = part.get_payload(decode=True) or b""
        print("Attachment:", part.get_filename(), hashlib.sha256(data).hexdigest())
    elif part.get_content_type() in ("text/plain", "text/html"):
        text = part.get_content()
        urls.update(re.findall(r"https?://[^\s<>\"']+", text))

for u in sorted(urls):
    defanged = u.replace("https://", "hxxps://").replace("http://", "hxxp://").replace(".", "[.]")
    print("URL:", defanged)
```

Output:

<!-- check: output -->
```
From: IT Support <support@examp1e.com>
Reply-To: helpdesk-verify@mail-example.test
Return-Path: <bounce@mailer.examp1e.com>
Subject: Action required: SSO session expiring
Authentication-Results: mx.ourcompany.example; spf=pass smtp.mailfrom=mailer.examp1e.com; dkim=pass header.d=examp1e.com; dmarc=pass
Top Received: from mail.examp1e.com (198.51.100.42) by mx.ourcompany.example with ESMTPS; Mon, 21 Dec 2026 10:15:00 +0000
URL: hxxps://login[.]examp1e[.]com/auth?t=abc
```

Notice how all three auth checks passed (`examp1e.com` with a `1`), while the `Reply-To` points elsewhere.

## Online lookups and confidentiality traps

Before sending a URL, domain, or attachment to any external tool, check what that tool does with your submission.

| Tool | What it does | Free vs. paid | Confidentiality and upload behavior |
|---|---|---|---|
| **urlscan.io** | Renders a URL in headless Chrome; captures DOM, screenshots, redirects, and IPs[^urlscan-faq] | Free community tier; commercial urlscan Pro[^urlscan-faq] | **Public** (frontpage/search), **Unlisted** (visible to vetted researchers and urlscan Pro), **Private** (only visible to you/scan ID holders, never shared with sponsors)[^urlscan-vis][^urlscan-faq] |
| **VirusTotal** | Checks files, URLs, hashes, and domains across 70+ AV and blocklist engines[^vt-how] | Free public web/API; commercial Private Scanning & Intelligence[^vt-how] | `"The contents of submitted files or pages may also be shared with premium VirusTotal customers."`[^vt-how] |
| **PhishTool** | Parses headers, links, and attachments into a phishing triage workspace[^phishtool] | Free Community (individual); paid Professional/Enterprise[^phishtool] | Cloud-hosted SaaS (EU storage); uploading `.eml` sends email contents off your network[^phishtool] |
| **CyberChef** | Decodes Base64, hex, URLs, and MIME chunks[^cyberchef] | Free, open source (Apache-2.0) | Runs client-side in your browser; no input is sent to a web server[^cyberchef][^cyberchef-repo] |

Two rules keep you out of trouble:

1. **Never send live user-specific URLs to a remote scanner.** Even a `Private` urlscan.io scan visits the URL with a headless browser.[^urlscan-faq] If the URL contains a single-use password-reset token, magic login link, or unsubscribe token, scanning it can redeem the token or reveal that the target mailbox is live. Strip query parameters down to the base path if you only want to inspect the landing page, or inspect the page source locally with `curl` from an isolated VM only when appropriate.
2. **Look up hashes before uploading files.** On VirusTotal, querying `/files/{id}` by SHA-256 checks whether an attachment is already known without exposing the file's contents.[^vt-api] Never upload an attachment or `.eml` containing customer data, invoices, or internal documents to a public VirusTotal tier.

For malicious executables, macro-enabled documents, or scripts attached to the email, switch to [Malware Triage for Defenders](malware_triage_for_defenders.md).

## Scope, contain, and prevent

A single reported email is rarely isolated to one inbox:

1. **Search mail logs** for the sender IP, `From` domain, `Message-ID`, subject, attachment SHA-256, and destination URL to find every other recipient.
2. **Purge or quarantine** matching delivered messages across mailboxes.
3. **Check who clicked:** correlate web proxy, DNS, or SSO logs for visits to the phishing domain. Anyone who entered credentials or approved an MFA prompt needs immediate session revocation and credential rotation ([respond_to_account_compromise](../../../skills/defensive_security/incident_response/respond_to_account_compromise/SKILL.md)).
4. **Block and harden:** block the domain/IP at your mail gateway and DNS filter, and ensure your own domain publishes strict SPF, DKIM, and DMARC so attackers cannot spoof you ([protect_email_domain](../../../skills/defensive_security/network_defense/protect_email_domain/SKILL.md)).

## Further reading

- [Malware Triage for Defenders](malware_triage_for_defenders.md): analyzing suspicious attachments extracted from phishing mail.
- [The Security Incident Response Lifecycle](incident_response_lifecycle.md): handling an account takeover if someone entered credentials.
- [Phishing-Resistant Authentication and Admin Accounts](../identity_and_access/phishing_resistant_authentication.md): why passkeys and hardware security keys stop credential phishing.

## References

[^rfc5321]: J. Klensin, *Simple Mail Transfer Protocol*, RFC 5321, October 2008, Section 4.4. https://www.rfc-editor.org/rfc/rfc5321 (accessed 2026-12-21).
[^rfc5322]: P. Resnick, *Internet Message Format*, RFC 5322, October 2008, Section 3.6.7. https://www.rfc-editor.org/rfc/rfc5322 (accessed 2026-12-21).
[^rfc8601]: M. Kucherawy, *Message Header Field for Indicating Message Authentication Status*, RFC 8601, May 2019, Sections 1 and 5. https://www.rfc-editor.org/rfc/rfc8601 (accessed 2026-12-21).
[^rfc7208]: S. Kitterman, *Sender Policy Framework (SPF) for Authorizing Use of Domains in Email, Version 1*, RFC 7208, April 2014. https://www.rfc-editor.org/rfc/rfc7208 (accessed 2026-12-21).
[^rfc9989]: T. Herr and J. Levine (eds.), *Domain-Based Message Authentication, Reporting, and Conformance (DMARC)*, RFC 9989, IETF, May 2026 (obsoletes RFC 7489). https://www.rfc-editor.org/rfc/rfc9989 (accessed 2026-12-21).
[^cyberchef]: GCHQ, *CyberChef*, README. https://raw.githubusercontent.com/gchq/CyberChef/master/README.md (accessed 2026-12-21).
[^cyberchef-repo]: gchq/CyberChef, GitHub releases. https://github.com/gchq/CyberChef/releases (accessed 2026-12-21).
[^urlscan-vis]: urlscan.io documentation, *Scan Visibility Levels*. https://docs.urlscan.io/pages/visibility.md (accessed 2026-12-21).
[^urlscan-faq]: urlscan.io documentation, *Frequently Asked Questions*. https://docs.urlscan.io/pages/faq.md (accessed 2026-12-21).
[^vt-how]: VirusTotal documentation, *How it works*. https://virustotal.readme.io/docs/how-it-works.md (accessed 2026-12-21).
[^vt-api]: VirusTotal API Reference, *Get a file report*. https://virustotal.readme.io/reference/file-info.md (accessed 2026-12-21).
[^phishtool]: PhishTool, *PhishTool Overview and FAQ*. https://www.phishtool.com/ (accessed 2026-12-21).
