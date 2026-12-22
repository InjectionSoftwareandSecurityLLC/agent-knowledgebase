---
title: Lookalike Domains and Brand Impersonation
summary: "Why lookalike domains bypass exact-domain email controls, how to spot them with dnstwist, openSquat and Certificate Transparency monitors (Cert Spotter, crt.sh, certstream-server-go), how to read DMARC aggregate signals, and how to handle defensive registrations and takedowns."
sensitivity: public
skills:
  - ../../../skills/defensive_security/threat_intelligence/monitor_brand_impersonation/SKILL.md
external: []
last_verified: 2026-12-21
---

# Lookalike Domains and Brand Impersonation

> **In short:** Email authentication only stops attackers who forge your *exact* domain; it does not stop someone who registers a lookalike domain with a typo, extra word or lookalike Unicode character. Detect impersonation early by scanning permutations with `dnstwist` or newly registered domains with `openSquat`, watching Certificate Transparency logs for your own domains with Cert Spotter, reviewing DMARC aggregate reports, and reporting active abuse to registrars and browser blocklists.

Attackers impersonate a product or organization in two ways: sending mail pretending to come from your domain, or registering a similar domain (`examp1e.com`, `example-login.com`, or an internationalized homograph) to host credential-harvesting pages and send phishing mail that passes its own SPF, DKIM and DMARC checks. Protecting your own domain's DNS records belongs in [protect_email_domain](../../../skills/defensive_security/network_defense/protect_email_domain/SKILL.md) and [attack surface management](../network_defense/attack_surface_management.md); this article covers watching the lookalike space outside your DNS zone.

## Why DMARC alone is not enough

RFC 9989, which obsoleted RFC 7489 in May 2026 as the DMARC specification, states the boundary explicitly: "DMARC can only be used to combat specific forms of exact-domain spoofing directly."[^rfc9989] If an attacker owns `yourbrand-support.example`, they publish valid SPF and DKIM records for that domain and pass DMARC cleanly.

Even so, DMARC aggregate feedback reports (RFC 9990) remain a useful defensive signal for your *own* domain.[^rfc9990] Sudden spikes in `dmarc=fail` reports from unfamiliar sending IPs show active spoofing attempts against your exact domain, while forensic or customer-forwarded phishes reveal which lookalike domains attackers pair with your brand name.

## Two monitoring angles: permutations vs. Certificate Transparency

| Need | How it works | Trade-offs |
|---|---|---|
| Permutation scanning (`dnstwist`, `openSquat`) | Generates typos, homoglyphs, bitsquats and brand-keyword variants, or filters daily newly registered domains (NRDs), then checks DNS/A/MX records[^dnstwist][^opensquat] | Catches domains before a TLS cert is issued (including mail-only phishing domains with MX records); generates noise on common words unless filtered to A/MX changes |
| Certificate Transparency (CT) monitoring (`certspotter`, `crt.sh`, `certstream-server-go`) | Watches public CT logs where CAs record issued TLS certificates (required by major browsers)[^certspotter-gh] | Immediately catches unauthorized certs for *your own* domains and HTTPS phishing sites; misses mail-only lookalikes that never request a TLS cert |

SSLMate's Cert Spotter documentation notes that Chrome, Safari, Firefox and Edge require certificates to appear in qualified CT logs, so any browser-trusted impersonation certificate for your domain shows up there—whether caused by DNS tampering, a compromised subdomain, or an unauthorized CA.[^certspotter-gh]

## Tools comparison (as of 2026-12)

| Tool | What it is | License | Maintainer | Maturity as of 2026-12 |
|---|---|---|---|---|
| [dnstwist](https://github.com/elceef/dnstwist) | Domain permutation fuzzer (homoglyphs, typos, dictionaries) with DNS, GeoIP and optional perceptual-hash checks[^dnstwist] | Apache-2.0 | Marcin Ulikowski (`elceef`) | Stable; 5,815 stars; release `20250130`, last push 2025-04-15 (not archived) |
| [openSquat](https://github.com/atenreiro/opensquat) | Scans daily newly registered domains against brand keywords using Levenshtein distance, homoglyphs and CT[^opensquat] | GPL-3.0 (open-core: free Community feed, paid Premium feed/API)[^opensquat] | Andre Tenreiro (`atenreiro`) | Active; 995 stars, last push 2026-10-27 (not archived)[^opensquat] |
| [Cert Spotter](https://github.com/SSLMate/certspotter) | Lightweight Go CT log monitor watching a domain watchlist without a local database; hosted service also offered[^certspotter-gh][^certspotter-web] | MPL-2.0 (self-hosted); commercial SaaS from $15/mo[^certspotter-web] | SSLMate | Active; 1,204 stars, tag `v0.26.4`, last push 2026-12-12 (not archived) |
| [crt.sh](https://crt.sh/) | Free public web and Postgres interface for searching CT logs | Free web service | Sectigo | Active public utility; rate-limited under heavy automated scraping |
| [certstream-server-go](https://github.com/d-Rickyy-b/certstream-server-go) | Self-hosted Go WebSocket server streaming live CT log entries (drop-in replacement for Calidog's server)[^certstream-go] | MIT | `d-Rickyy-b` | Active; `v1.10.2` released 2026-12-08 (247 stars); Calidog's original Elixir repo last pushed 2026-02-17 |

**Confidentiality note:** Running `dnstwist` locally sends DNS queries to your configured resolver (your ISP or chosen DNS-over-HTTPS resolver sees which domains you probe). Enabling optional third-party checks in `openSquat` such as VirusTotal or Quad9 sends candidate domains to those services.[^opensquat]

## Checking IDN homographs in code

Internationalized Domain Names (IDNs) encode non-ASCII characters into ASCII Punycode (`xn--...`) for DNS. Attackers register domains mixing Cyrillic or Greek lookalike letters with Latin ones. Normalizing domains to Punycode before comparison prevents visual confusion in triage scripts:

<!-- check: run -->
```python
def to_punycode(domain):
    return domain.strip().lower().encode("idna").decode("ascii")


real = "example.com"
lookalike = "еxample.com"  # leading Cyrillic 'е' (U+0435)
print("real:     ", to_punycode(real))
print("lookalike:", to_punycode(lookalike))
print("same?     ", to_punycode(real) == to_punycode(lookalike))
```

Output:

<!-- check: output -->
```
real:      example.com
lookalike: xn--xample-2of.com
same?      False
```

## Defensive registrations vs. active response

Registering every typo or TLD of your brand does not scale: thousands of permutations exist for any six-letter name, and renewal costs compound yearly. A sensible policy for a small team is:

- **Register selectively:** buy only the obvious singular/plural, common-typo or hyphenated `.com` variants of your primary login and brand domain, configure them with restrictive DNS (no MX, or a null `v=spf1 -all` plus `v=DMARC1; p=reject;`, and redirect or park safely).
- **Monitor the rest:** track newly registered lookalikes that gain `A`, `AAAA` or `MX` records. A registered domain with no DNS records is usually domain parking; a lookalike that adds an `MX` record or a cloned login page is an active phishing threat.

## Takedowns and reporting

When an external domain actively impersonates your product or tricks users:

1. **Preserve evidence safely:** record DNS answers, RDAP/WHOIS registrar data, CT log timestamps and headers from any reported phishing email. Fetch live phishing URLs only from an isolated sandbox, never from a work browser holding session cookies.
2. **Report to browser and mail blocklists:** submit deceptive URLs to [Google Safe Browsing](https://safebrowsing.google.com/safebrowsing/report_phish/)[^gsb] and [Microsoft Security Intelligence](https://www.microsoft.com/en-us/wdsi/support/report-unsafe-site)[^ms-unsafe] so browsers and Defender warn users within hours, faster than domain suspension.
3. **Report to the registrar and hosting provider:** ICANN's phishing guidance notes that registrars and hosting providers maintain abuse contacts to investigate domain and content abuse when given concrete evidence of impersonation or phishing.[^icann]
4. **Block internally:** add confirmed impersonation domains to your mail gateway deny list and internal DNS sinkhole while external takedowns proceed.

## Further reading

- [Attack Surface Management](../network_defense/attack_surface_management.md): monitoring your own exposed IPs, domains and certificates.
- [protect_email_domain](../../../skills/defensive_security/network_defense/protect_email_domain/SKILL.md): SPF, DKIM and DMARC configuration for your own domains.

## References

[^rfc9989]: T. Wicinski, Ed., *RFC 9989: Domain-Based Message Authentication, Reporting, and Conformance (DMARC)*, IETF, May 2026. https://www.rfc-editor.org/rfc/rfc9989.html (accessed 2026-12-21).
[^rfc9990]: A. Brotman, Ed., *RFC 9990: Domain-Based Message Authentication, Reporting, and Conformance (DMARC) Aggregate Reporting*, IETF, May 2026. https://www.rfc-editor.org/rfc/rfc9990.html (accessed 2026-12-21).
[^dnstwist]: Marcin Ulikowski, *dnstwist* repository. https://github.com/elceef/dnstwist (accessed 2026-12-21).
[^opensquat]: Andre Tenreiro, *openSquat* repository. https://github.com/atenreiro/opensquat (accessed 2026-12-21).
[^certspotter-gh]: SSLMate, *Cert Spotter* GitHub repository. https://github.com/SSLMate/certspotter (accessed 2026-12-21).
[^certspotter-web]: SSLMate, *Cert Spotter Product Page*. https://sslmate.com/certspotter/ (accessed 2026-12-21).
[^certstream-go]: `d-Rickyy-b`, *certstream-server-go* repository. https://github.com/d-Rickyy-b/certstream-server-go (accessed 2026-12-21).
[^gsb]: Google, *Report a Phishing Page — Google Safe Browsing*. https://safebrowsing.google.com/safebrowsing/report_phish/ (accessed 2026-12-21).
[^ms-unsafe]: Microsoft, *Report an unsafe site — Microsoft Security Intelligence*. https://www.microsoft.com/en-us/wdsi/support/report-unsafe-site (accessed 2026-12-21).
[^icann]: ICANN, *About Phishing*. https://www.icann.org/resources/pages/phishing-2013-05-03-en (accessed 2026-12-21).
