---
title: Email Domain Protection
summary: "How to stop attackers from spoofing your domain and downgrading mail transport: SPF, DKIM, DMARC to p=reject under RFC 9989, aggregate reporting tools (parsedmarc and hosted analyzers), MTA-STS and TLS-RPT, optional BIMI, and Null MX for parked domains."
sensitivity: public
skills:
  - ../../../skills/defensive_security/network_defense/protect_email_domain/SKILL.md
external:
  - path: ../../engineering/infrastructure/dns.md
    by: author
    summary: >
      How DNS records, TTLs, and CNAME rules work; email domain protection
      publishes TXT, MX, and CNAME records on those zones.
last_verified: 2026-12-21
---

# Email Domain Protection

> **In short:** Publish SPF, DKIM, and DMARC—moving from `p=none` while reading aggregate reports (`rua`) through `p=quarantine` to `p=reject`—so receivers discard mail forged with your domain. Add MTA-STS and TLS-RPT to stop SMTP downgrade attacks on mail you receive, lock down parked domains that send no mail with a Null MX (`MX 0 .`) and `p=reject`, and leave BIMI as an optional brand extra.

Any domain in DNS can be forged in a `From:` header unless its owner publishes authentication policies. Protecting outbound domain reputation is the mirror image of verifying inbound email before an app or agent acts on it; inbound verification and `Authentication-Results` handling live in [defending agents triggered by email, webhooks and chat](../ai_defense/inbound_agent_defense.md) and are not repeated here.

## Stopping domain spoofing: SPF, DKIM, and DMARC

Three standards work together to bind your domain name to the servers and keys authorized to send for it:

- **SPF (RFC 7208)** lets a domain owner "explicitly authorize the hosts that are allowed to use their domain names" via a TXT record at the domain apex or sending subdomain.[^rfc7208] SPF checks only the SMTP envelope sender (`RFC5321.MailFrom`), not the visible `From:` header, and breaks when mail is forwarded by an intermediate relay.[^rfc9989] SPF also enforces a strict overall limit of 10 DNS-querying mechanisms or modifiers (`include`, `a`, `mx`, `ptr`, `exists`, `redirect`) per evaluation; exceeding 10 triggers a `permerror`.[^rfc7208]
- **DKIM (RFC 6376)** lets a signing domain "claim some responsibility for a message" by attaching a cryptographic signature verified against a public key published under `<selector>._domainkey.<domain>`.[^rfc6376] Unlike SPF, DKIM survives most forwarding as long as headers and body are preserved.[^rfc9989]
- **DMARC (RFC 9989)** ties SPF and DKIM to the visible Author Domain (`From:` header) through *identifier alignment*: a DMARC pass requires either an aligned SPF pass or an aligned DKIM pass.[^rfc9989] **RFC 9989**, published May 2026 on the Standards Track, obsoletes RFCs 7489 and 9091, while **RFC 9990** defines the accompanying aggregate reporting schema.[^rfc9989][^rfc9990]

### Moving safely to `p=reject`

A DMARC record at `_dmarc.<domain>` declares the policy (`p=none`, `p=quarantine`, or `p=reject`), an optional `np=` policy for non-existent subdomains introduced in RFC 9989, and `rua=` addresses for aggregate reports.[^rfc9989]

RFC 9989 is explicit that jumping straight to `p=reject` breaks legitimate mail if you have not mapped every sender—and warns that domains relying only on SPF without DKIM will fail when recipients use alumni forwarders or role aliases.[^rfc9989] It recommends staging any move to enforcement by running `p=none` for at least a month while reviewing aggregate reports, followed by `p=quarantine` for an equally long period before `p=reject`.[^rfc9989]

1. **Inventory every sender.** SaaS billing, support desks, transactional mailers, marketing tools, and status pages each send as your domain. Give each its own DKIM selector (and a dedicated subdomain such as `mail.example.com` where possible so one vendor's failure does not affect root mail).
2. **Start at `v=DMARC1; p=none; rua=mailto:...`.** Collect XML aggregate reports until every legitimate sender passes aligned DKIM and SPF.
3. **Move to `p=quarantine`, then `p=reject`.** Once reports show 100% legitimate pass rates, enforce `p=quarantine` and then `p=reject` (adding `np=reject` if you want receivers to reject spoofed non-existent subdomains explicitly).[^rfc9989]

The check below catches two common mistakes before records go live: an SPF record exceeding RFC 7208's 10-lookup cap, and a DMARC record set to `p=reject` without a reporting address or with a typo.

<!-- check: run -->
```python
DNS_LOOKUP_MECHS = ("include:", "a", "mx", "ptr", "exists:", "redirect=")


def spf_lookups(record: str) -> int:
    count = 0
    for term in record.split():
        bare = term.lstrip("+-~?").lower()
        if bare == "a" or bare.startswith(("a:", "a/")) or bare == "mx" or bare.startswith(("mx:", "mx/")) or bare == "ptr" or bare.startswith("ptr:") or bare.startswith(("include:", "exists:", "redirect=")):
            count += 1
    return count


def check_dmarc(record: str) -> list[str]:
    tags = dict(part.strip().split("=", 1) for part in record.split(";") if "=" in part)
    issues = []
    if tags.get("v") != "DMARC1":
        issues.append("missing v=DMARC1")
    if tags.get("p") not in ("none", "quarantine", "reject"):
        issues.append(f"invalid policy p={tags.get('p')!r}")
    if "rua" not in tags:
        issues.append("missing rua= aggregate report destination")
    return issues


spf = "v=spf1 include:_spf.google.com include:sendgrid.net include:mailgun.org -all"
print("spf_lookups:", spf_lookups(spf), "ok:", spf_lookups(spf) <= 10)
print("dmarc_issues:", check_dmarc("v=DMARC1; p=reject; np=reject; rua=mailto:dmarc@example.com") or "none")
```

Output:

<!-- check: output -->
```
spf_lookups: 3 ok: True
dmarc_issues: none
```

## Reading DMARC aggregate reports

Raw DMARC aggregate reports are gzipped or zipped XML files sent daily by receivers. You can inspect them two ways:

- **Self-hosted: `parsedmarc`.** An Apache-2.0 Python CLI and module that parses RFC 7489 and RFC 9990 DMARC aggregate reports, failure reports, and RFC 8460 TLS-RPT reports from IMAP, Microsoft Graph, or the Gmail API and ships them to OpenSearch/Grafana, Elasticsearch/Kibana, PostgreSQL, or syslog.[^parsedmarc-readme] Note that `parsedmarc` is maintained by a single developer, so factor bus-factor monitoring into your dependency checks.[^parsedmarc-readme]
- **Hosted analyzers.** Cloudflare DMARC Management is available at no extra cost on all plans for domains using Cloudflare DNS, showing which sources pass or fail SPF, DKIM, and DMARC.[^cf-dmarc] Dedicated commercial analyzers—such as Valimail, Dmarcian, OnDMARC, Agari Brand Protection, and Proofpoint Email Fraud Defense—add multi-domain management and vendor identification when managing many domains.[^parsedmarc-readme]

**Confidentiality note.** Aggregate reports (`rua`) contain sender IPs and volume counts, not message contents; failure/forensic reports (`ruf`) can contain message headers or bodies, so most small teams omit `ruf` or restrict where `ruf` mail lands.

## Transport security: MTA-STS and TLS-RPT

SPF, DKIM, and DMARC do not encrypt mail in transit between SMTP servers. By default, opportunistic `STARTTLS` can be stripped by an active attacker on the wire.

- **MTA-STS (RFC 8461)** lets a receiving domain declare that it supports TLS and specify whether sending servers should refuse to deliver to MX hosts that lack TLS with a trusted certificate.[^rfc8461] It uses two pieces: a DNS TXT record at `_mta-sts.<domain>` (`v=STSv1; id=<timestamp>;`) and a plain-text policy file served over HTTPS at `https://mta-sts.<domain>/.well-known/mta-sts.txt`.[^rfc8461] Deploy with `mode: testing` first, verify reports, and then switch to `mode: enforce`.[^rfc8461]
- **TLS-RPT (RFC 8460)** lets sending servers report TLS negotiation failures and potential downgrade attacks to a `mailto:` or `https:` endpoint published at `_smtp._tls.<domain>` (`v=TLSRPTv1;rua=mailto:...`).[^rfc8460] Always publish TLS-RPT alongside MTA-STS so an expired certificate on your MX host is caught before mail bounces silently.

## Parked and non-sending domains

Domains you register for brand protection, redirects, or future use are prime targets for spoofing if left without email records. RFC 7505 defines the **Null MX** record (`MX 0 .`): a single MX record with preference `0` and `.` as the exchange host announces that the domain accepts no mail, preventing senders from falling back to the domain's `A`/`AAAA` web IP.[^rfc7505] Combine three records on every domain that neither sends nor receives email:

- `example.com. IN MX 0 .` (and no other MX records)[^rfc7505]
- `example.com. IN TXT "v=spf1 -all"`
- `_dmarc.example.com. IN TXT "v=DMARC1; p=reject;"` (plus `np=reject;` if desired)

## BIMI: optional brand display

Brand Indicators for Message Identification (BIMI) lets domain owners publish an SVG logo via a DNS TXT record so participating receivers can display it next to authenticated messages.[^bimi-draft] BIMI remains an active Internet-Draft (`draft-brand-indicators-for-message-identification`) rather than a finalized RFC, requires strong DMARC enforcement (`p=reject`, or `p=quarantine` with `pct=100`), and major receivers require paid Mark Certificates (VMCs or CMCs).[^bimi-draft] Treat BIMI as optional marketing polish after SPF, DKIM, DMARC `p=reject`, MTA-STS, and TLS-RPT are already enforced.

## Tool landscape and maturity (as of 2026-12)

| Tool | What it is | License | Maintainer | Maturity (as of 2026-12) |
|---|---|---|---|---|
| `parsedmarc`[^parsedmarc-readme] | Self-hosted Python parser for DMARC (`rua`/`ruf`, RFC 9990/7489) and TLS-RPT (RFC 8460) | Apache-2.0 | `domainaware` (single developer) | Active; `11.3.0` (2026-11-11), not archived |
| Cloudflare DMARC Management[^cf-dmarc] | Hosted DMARC source and report viewer for Cloudflare DNS zones | Proprietary (included on all Cloudflare DNS plans) | Cloudflare | Commercial SaaS; active |
| Commercial DMARC platforms (Valimail, Dmarcian, OnDMARC)[^parsedmarc-readme] | Managed DMARC reporting, sender discovery, and SPF management | Proprietary (paid) | Respective vendors | Commercial SaaS; active |

## Common traps

- **Jumping to `p=reject` without reading `rua` reports.** A forgotten CRM, helpdesk, or billing provider gets silently rejected by recipients.
- **Relying on SPF without DKIM.** RFC 9989 warns that indirect flows such as forwarders break SPF, so `p=reject` domains must sign mail with DKIM.[^rfc9989]
- **Exceeding SPF's 10-DNS-lookup limit.** Chaining too many `include:` entries causes a `permerror` and breaks SPF alignment.
- **Forgetting parked domains.** Leaving a secondary domain with no MX, SPF, or DMARC invites spoofers to use it in look-alike phishing.
- **Enabling MTA-STS `enforce` without TLS-RPT.** A certificate mismatch on your mail server drops inbound mail with no visibility.

## Perspectives

Whether a domain with general employees who post to external Internet mailing lists should set `p=reject` is an explicit trade-off in RFC 9989: RFC 9989 recommends `p=quarantine` or careful testing for those domains because mailing-list relays can break DKIM signatures and trigger automated unsubscribes on hard rejects, whereas domains sending automated or transactional mail (or prohibiting mailing-list posts) can safely enforce `p=reject`.[^rfc9989]

## Further reading

- [RFC 9989](https://www.rfc-editor.org/rfc/rfc9989.txt) (DMARC) and [RFC 9990](https://www.rfc-editor.org/rfc/rfc9990.txt) (DMARC aggregate reporting) for the May 2026 standard.
- [RFC 8461](https://www.rfc-editor.org/rfc/rfc8461.txt) (MTA-STS) and [RFC 8460](https://www.rfc-editor.org/rfc/rfc8460.txt) (TLS-RPT) for SMTP transport security.
- [Defending agents triggered by email, webhooks and chat](../ai_defense/inbound_agent_defense.md) for verifying inbound messages safely.

## References

[^rfc7208]: S. Kitterman, *RFC 7208: Sender Policy Framework (SPF) for Authorizing Use of Domains in Email, Version 1*, IETF, April 2014. https://www.rfc-editor.org/rfc/rfc7208.txt (accessed 2026-12-21).
[^rfc6376]: D. Crocker, T. Hansen, and M. Kucherawy (eds.), *RFC 6376: DomainKeys Identified Mail (DKIM) Signatures*, IETF, September 2011. https://www.rfc-editor.org/rfc/rfc6376.txt (accessed 2026-12-21).
[^rfc9989]: T. Herr and J. Levine (eds.), *RFC 9989: Domain-Based Message Authentication, Reporting, and Conformance (DMARC)*, IETF, May 2026. https://www.rfc-editor.org/rfc/rfc9989.txt (accessed 2026-12-21).
[^rfc9990]: A. Brotman (ed.), *RFC 9990: DMARC Aggregate Reporting*, IETF, May 2026. https://www.rfc-editor.org/rfc/rfc9990.txt (accessed 2026-12-21).
[^rfc7505]: J. Levine and M. Delany, *RFC 7505: A "Null MX" No Service Resource Record for Domains That Accept No Mail*, IETF, June 2015. https://www.rfc-editor.org/rfc/rfc7505.txt (accessed 2026-12-21).
[^rfc8461]: D. Margolis et al., *RFC 8461: SMTP MTA Strict Transport Security (MTA-STS)*, IETF, September 2018. https://www.rfc-editor.org/rfc/rfc8461.txt (accessed 2026-12-21).
[^rfc8460]: D. Margolis et al., *RFC 8460: SMTP TLS Reporting*, IETF, September 2018. https://www.rfc-editor.org/rfc/rfc8460.txt (accessed 2026-12-21).
[^bimi-draft]: S. Blank et al., *Brand Indicators for Message Identification (BIMI)*, IETF Internet-Draft `draft-brand-indicators-for-message-identification-15`. https://datatracker.ietf.org/doc/draft-brand-indicators-for-message-identification/ (accessed 2026-12-21).
[^parsedmarc-readme]: `domainaware`, *parsedmarc README* (`Apache-2.0`, `11.3.0`, 2026-11-11). https://raw.githubusercontent.com/domainaware/parsedmarc/master/README.md (accessed 2026-12-21).
[^cf-dmarc]: Cloudflare, *Cloudflare DMARC Management Overview*, Cloudflare Docs, updated May 5, 2026. https://developers.cloudflare.com/dmarc-management/ (accessed 2026-12-21).
