---
name: monitor_brand_impersonation
description: >
  Detect and respond to lookalike domains, typosquatting, homograph attacks
  and unauthorized TLS certificates targeting your brand or domains. Use when
  setting up domain monitoring, reviewing DMARC failure signals or handling a
  phishing lookalike takedown.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/threat_intelligence/lookalike_domains.md
external: []
---

# Monitor Brand Impersonation

**Use this when:** you own a public product or organization domain and want early warning of lookalike domains, cloned login pages or unauthorized certificates.

## Rules
- Never assume DMARC catches lookalike domains: RFC 9989 notes that DMARC only addresses exact-domain spoofing directly. Configure SPF, DKIM and DMARC properly first ([protect_email_domain](../../network_defense/protect_email_domain/SKILL.md)).
- Separate *your own domain* certificate monitoring (alert on every unexpected cert) from *lookalike domain* monitoring (watch newly registered permutations and CT logs).
- Keep defensive domain registrations selective: register the highest-risk lookalikes of your primary login or brand domain rather than trying to buy thousands of permutations.
- Never attack, probe or log into a suspected phishing site from corporate hosts or accounts; inspect DNS/CT metadata and fetch safely only from an isolated environment if needed for evidence.

## Steps
1. Monitor Certificate Transparency logs for your own domain tree first using SSLMate Cert Spotter (`certspotter` with `.yourdomain.com` in the watchlist and `certspotter-authorize` for expected certs) or `crt.sh` queries.
2. Generate high-risk typosquat, homoglyph and hyphenation permutations for your primary domain with `dnstwist --registered --format json` on a weekly schedule, and alert only on newly registered domains or domains that gain MX or A records.
3. For broader daily newly-registered-domain (NRD) brand matching, run `openSquat` against your brand keywords (community mode uses its free feed; verify Quad9/VirusTotal lookup privacy before enabling external checks).
4. Review DMARC aggregate reports (RFC 9990) and customer-reported phishing emails for spoofed-display-name or lookalike sending domains.
5. When a live impersonation site or malicious MX record appears: capture evidence (WHOIS/RDAP, DNS records, CT log entry, URL screenshot in an isolated sandbox), report the domain to its registrar abuse contact and hosting provider, and submit the URL to Google Safe Browsing and Microsoft Security Intelligence.
6. Block confirmed lookalike domains in your own mail gateway and DNS resolver while takedowns process.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Domain permutation & DNS check | `dnstwist` | `openSquat` (daily NRD keyword feed) | `dnstwist` Apache-2.0, local DNS queries; `openSquat` GPL-3.0 open-core |
| Own-domain CT monitoring | `SSLMate/certspotter` | `crt.sh` (ad-hoc search), hosted Cert Spotter | `certspotter` MPL-2.0 self-hosted Go daemon; hosted from $15/mo |
| Live CT firehose streaming | `certstream-server-go` | Hosted Cert Spotter | MIT (`d-Rickyy-b/certstream-server-go`); heavy bandwidth vs watchlist polling |
| Browser/mail blocklist reporting | Google Safe Browsing + Microsoft | Registrar & host abuse contacts | Free web submission forms; registrar takedown requires abuse evidence |

## Decisions
- If a newly registered lookalike has no A/MX records and is parked → log and re-check on schedule; do not file an abuse takedown without malicious or infringing evidence.
- If a lookalike gains MX records → alert immediately (likely phishing sender setup) and block at your own mail gateway.
- If you see an unauthorized certificate for *your own* domain in CT logs → treat as a potential DNS, subdomain-takeover or CA compromise and trigger [respond_to_security_incident](../../incident_response/respond_to_security_incident/SKILL.md).
- If unsure → grill the maintainer.
