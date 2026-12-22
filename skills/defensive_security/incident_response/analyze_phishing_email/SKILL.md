---
name: analyze_phishing_email
description: >
  Triage a reported or suspicious email safely without detonating links or
  attachments: inspect raw .eml headers bottom-to-top, verify
  Authentication-Results, extract and defang URLs locally, use urlscan.io
  Private scans and hash-only VirusTotal lookups, scope other recipients, and
  quarantine matches. Use when investigating suspected phishing.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/incident_response/phishing_analysis.md
external: []
---

# Analyze Phishing Email

**Use this when:** a user reports a suspicious message or an alert flags inbound phishing, credential harvesting, or a malicious email attachment.

## Rules
- **Never click links or open attachments on your workstation**; work from the raw `.eml` source with remote content disabled.
- **Read `Received` headers bottom-to-top** and trust only hops and `Authentication-Results` headers stamped by your own receiving mail gateway.
- **Treat passing SPF/DKIM/DMARC as non-conclusive**; lookalike domains publish valid auth records for themselves.
- **Defang URLs** (`hxxps://`, `[.]`) before pasting into chat, tickets, or notes.
- **Never upload confidential emails or live single-use URLs to public tools**: VirusTotal shares submitted files/pages with premium subscribers, PhishTool Community uploads to its EU cloud, and even a `Private` urlscan.io scan fetches the URL in headless Chrome (which can burn reset/magic tokens).

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Raw email inspection | Python `email` stdlib / plain-text `.eml` | Thunderbird (remote content off), PhishTool Community | Local parsing sends zero data off-host; PhishTool Community is free for individuals but cloud-hosted |
| Decoding obfuscated parts | CyberChef (local copy) | Python (`base64`, `quopri`) | Apache-2.0, runs client-side in browser |
| Safe URL rendering | `urlscan.io` (`Private` visibility) | Isolated VM + `curl` | `Public` and `Unlisted` expose URLs to third parties; strip user-specific tokens before scanning |
| Attachment / hash check | VirusTotal hash lookup (`/files/{id}`) | [triage_suspicious_file](../triage_suspicious_file/SKILL.md) | Query SHA-256 first; never upload sensitive attachments to public VT |

## Steps
1. Export the message as raw `.eml` (or copy original source); keep remote images blocked.
2. Check headers:
   - Read `Received` bottom-to-top to find the external IP that connected to your MX.
   - Check your gateway's `Authentication-Results` (`spf`, `dkim`, `dmarc`).
   - Compare `From`, `Return-Path`, `Reply-To`, and `Message-ID` for display-name spoofs or lookalike/punycode (`xn--`) domains.
3. Parse MIME parts locally to extract URLs and compute SHA-256 hashes of any attachments without writing or executing payloads on your host OS.
4. Enrich indicators carefully:
   - Look up attachment SHA-256 hashes and domain/IP reputation without uploading raw files.
   - If a landing page must be rendered, strip personal/reset tokens and submit to `urlscan.io` with **Private** visibility.
   - Hand off binary, script, or macro attachments to [triage_suspicious_file](../triage_suspicious_file/SKILL.md).
5. Scope and contain across your mail system: search for sender IP, `From` domain, `Message-ID`, subject, and URL/attachment hashes; purge or quarantine delivered copies.
6. Check proxy, DNS, and IdP logs for clicks or logins; if anyone interacted with the lure, run [respond_to_account_compromise](../respond_to_account_compromise/SKILL.md).
7. Harden your own domain's email authentication with [protect_email_domain](../../network_defense/protect_email_domain/SKILL.md) if domain spoofing was involved.

## Decisions
- If the email contains a live password-reset or OAuth link → do not submit it to any remote URL scanner; inspect the domain and path offline.
- If a user entered credentials or approved an MFA prompt → treat as an active account compromise immediately.
- If unsure → grill the maintainer.
