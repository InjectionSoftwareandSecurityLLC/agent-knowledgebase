---
name: protect_email_domain
description: >
  Protect your domains from email spoofing and SMTP transport downgrade:
  configure SPF, DKIM, and DMARC to p=reject (RFC 9989), deploy MTA-STS and
  TLS-RPT, collect aggregate reports with parsedmarc or hosted analyzers, lock
  down parked domains with Null MX, and optionally add BIMI. Use when launching
  a domain, adding an email sender, or hardening DNS.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/network_defense/email_domain_protection.md
external: []
---

# Protect the Email Domain

**Use this when:** configuring DNS for a sending or parked domain, onboarding a new mail service, or enforcing anti-spoofing policies. Scope: outbound domain reputation and transport security; for verifying inbound mail to an app or agent, see [secure_inbound_agents](../../ai_defense/secure_inbound_agents/SKILL.md).

## Rules
- Publish SPF (`v=spf1 ... -all` or `~all` during rollout), DKIM on every sender, and DMARC (`_dmarc.<domain>`). Never rely on SPF alone when enforcing `p=reject` (forwarding breaks SPF).
- Keep SPF within 10 DNS-querying mechanisms/modifiers (`include`, `a`, `mx`, `ptr`, `exists`, `redirect`).
- Never jump straight to `p=reject` on an active domain: stage `p=none` → `p=quarantine` → `p=reject` while reviewing `rua` aggregate reports.
- Omit `ruf` (forensic/failure) reporting by default so message headers/snippets are not emailed to an analyzer inbox.
- Pair MTA-STS (`_mta-sts.<domain>` + `https://mta-sts.<domain>/.well-known/mta-sts.txt`) with TLS-RPT (`_smtp._tls.<domain>`) and stage `mode: testing` before `mode: enforce`.
- Give every parked or non-sending domain Null MX (`MX 0 .`), `v=spf1 -all`, and `v=DMARC1; p=reject;`.
- Treat BIMI as optional polish, only after `p=reject` (or `p=quarantine` with `pct=100`) is stable.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| DMARC & TLS-RPT aggregate report parser | Cloudflare DMARC Management (if on Cloudflare DNS) | `parsedmarc` (self-hosted), Valimail / Dmarcian / OnDMARC (paid SaaS) | Cloudflare DMARC Management included on all plans; `parsedmarc` is free, Apache-2.0, supports RFC 9990 & TLS-RPT (single developer); send only `rua` reports, not `ruf` |
| DNS verification | `dig +noall +answer` + `curl -I` | Provider DNS dashboards | Built-in CLI; verify TXT records at apex, `_dmarc`, `<sel>._domainkey`, `_mta-sts`, `_smtp._tls`, and HTTPS MTA-STS policy file |

## Steps
1. **Inventory senders:** list every service allowed to send as your domain (workspace email, transactional API, billing, support). Use a dedicated subdomain (for example `mail.example.com`) for third-party bulk/transactional senders when possible.
2. **Enable DKIM** for every sender using 2048-bit keys where supported, and publish the exact SPF record keeping total DNS lookups at 10 or fewer.
3. **Publish DMARC in monitor mode:** `_dmarc.<domain> TXT "v=DMARC1; p=none; rua=mailto:<dmarc-reports-addr>;"` and connect Cloudflare DMARC Management or `parsedmarc`.
4. **Verify all legitimate sources pass** aligned DKIM or SPF for at least a month (or until zero unaligned legitimate mail appears), then step to `p=quarantine` and finally `p=reject` (with `np=reject` if you want explicit non-existent subdomain rejection).
5. **Deploy TLS-RPT and MTA-STS** for domains that receive mail: publish `_smtp._tls.<domain>` (`v=TLSRPTv1;rua=mailto:<tlsrpt-addr>`), host `/.well-known/mta-sts.txt` on `mta-sts.<domain>` with `mode: testing`, publish `_mta-sts.<domain>`, verify clean TLS-RPT reports, then switch to `mode: enforce` and bump the `id=` tag.
6. **Lock down parked domains:** publish `MX 0 .` (no other MX records), `TXT "v=spf1 -all"`, and `_dmarc.<domain> TXT "v=DMARC1; p=reject; np=reject;"`.
7. **Verify with `dig` and `curl`:** check every published TXT/MX record and confirm `https://mta-sts.<domain>/.well-known/mta-sts.txt` returns HTTP 200 with a valid TLS certificate.

## Decisions
- If a domain has staff posting to external Internet mailing lists → evaluate `p=quarantine` rather than `p=reject` to avoid mailing-list bounces.
- If SPF approaches 10 lookups → remove unused `include:` entries or move a third-party sender onto its own subdomain rather than using brittle IP flattening scripts.
- If marketing requests a brand logo in inboxes (BIMI) → confirm DMARC is at `p=reject` first and budget for a VMC/CMC.
- If unsure → grill the maintainer.
