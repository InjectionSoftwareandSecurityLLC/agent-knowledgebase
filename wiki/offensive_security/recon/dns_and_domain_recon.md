---
title: DNS and Domain Recon
summary: What DNS and WHOIS records reveal about a target's infrastructure, and the line between reading a passive repository and querying the target's own nameservers.
sensitivity: public
skills:
  - ../../../skills/offensive_security/recon/run_osint/SKILL.md
  - ../../../skills/offensive_security/recon/scan_network/SKILL.md
external: []
last_verified: 2026-12-12
---

# DNS and Domain Recon

> **In short:** DNS records map a domain to the hosts, mail servers, and third-party services behind it; WHOIS maps a domain to who registered it and what IP space is allocated to them. Both can be read from a third party's archive (passive) or asked directly of the target's own servers (active) — the method matters for scope and detectability even though the information is the same.

A domain name is a pointer, not infrastructure. Resolving it, and reading everything else published alongside it, turns a single name in a scope file into a list of hosts, mail paths, and third-party dependencies worth checking.

## What DNS records expose

MITRE ATT&CK's DNS sub-technique lists exactly what's recoverable: "registered name servers as well as records that outline addressing for a target's subdomains, mail servers, and other hosts," adding that "DNS MX, TXT, and SPF records may also reveal the use of third party cloud and SaaS providers, such as Office 365, G Suite, Salesforce, or Zendesk."[^t1590-002] Each record type answers a different question:

| Record | Reveals |
|---|---|
| A / AAAA | The IP address(es) a hostname resolves to |
| MX | Which mail provider handles the domain's email (often a third-party SaaS provider) |
| TXT / SPF / DKIM | Mail-sending authorization and provider fingerprints, sometimes verification tokens for other third-party services |
| NS | Which name servers are authoritative — often naming a DNS or hosting provider |
| CNAME | Aliases, frequently used for CDN and SaaS endpoints |

## Passive: reading what's already been logged

Querying the target's own authoritative nameservers is an active technique (below). Reading a **passive DNS** repository — a third party's archive of DNS answers it has already logged from other traffic — is not: "Threat actors can query nameservers for a target organization directly, or search through centralized repositories of logged DNS query responses (known as passive DNS)."[^t1596-001] This is the preferred first step precisely because the target never sees it, and it often surfaces historical records (an old subdomain, a retired IP) that a live query no longer returns.

**WHOIS** is the other major passive-domain source. Public registries publish it by design: "WHOIS data is stored by regional Internet registries (RIR) responsible for allocating and assigning Internet resources such as domain names. Anyone can query WHOIS servers for information about a registered domain, such as assigned IP blocks, contact information, and DNS nameservers."[^t1596-002] A WHOIS record for a domain, or for an IP block found some other way, routinely confirms or extends the scope file's asset list — an IP range registered to the client that wasn't named, for instance, which is a finding to flag per [work within scope](../../../skills/offensive_security/methodology/work_within_scope/SKILL.md), not a target to assume into scope.

## Active: querying the target's own infrastructure

Directly resolving a hostname against the target's own authoritative nameservers, or walking a zone, reaches the target's own infrastructure and is active reconnaissance in the same sense as a port scan. A brute-force **subdomain enumeration** pass — trying a wordlist of common hostnames against the target's DNS — is the clearest example: each guess is a query the target's nameserver answers (or doesn't), so it's logged the same way a scan is, and it belongs under the same scope and pacing discipline as [network scanning](network_scanning.md).

## IP address ranges

A domain usually resolves into one small part of a much larger block the organization owns. ATT&CK's IP Addresses sub-technique explains why the whole block matters: "IP addresses may also enable an adversary to derive other details about a victim, such as organizational size, physical location(s), Internet service provider, and where/how their publicly-facing infrastructure is hosted."[^t1590-005] WHOIS on any IP in the range, or a passive-DNS search across the block, often turns one scoped domain into the full set of hosts behind it — all still subject to the scope file, which governs the range, not just the one name a client happened to write down.

## What this feeds

DNS and WHOIS results are the hostname and IP-range list that [network scanning](network_scanning.md) and [service enumeration](service_enumeration.md) actually scan, and the SaaS/CDN hints (an MX record naming a mail provider, a CNAME naming a CDN) that tell [attack surface mapping](attack_surface_mapping.md) which parts of the target picture are third-party infrastructure rather than the client's own.

## References

[^t1590-002]: MITRE ATT&CK, *Gather Victim Network Information: DNS, Sub-technique T1590.002*, Enterprise Matrix. https://attack.mitre.org/techniques/T1590/002/ (accessed 2026-12-12).
[^t1590-005]: MITRE ATT&CK, *Gather Victim Network Information: IP Addresses, Sub-technique T1590.005*, Enterprise Matrix. https://attack.mitre.org/techniques/T1590/005/ (accessed 2026-12-12).
[^t1596-001]: MITRE ATT&CK, *Search Open Technical Databases: DNS/Passive DNS, Sub-technique T1596.001*, Enterprise Matrix. https://attack.mitre.org/techniques/T1596/001/ (accessed 2026-12-12).
[^t1596-002]: MITRE ATT&CK, *Search Open Technical Databases: WHOIS, Sub-technique T1596.002*, Enterprise Matrix. https://attack.mitre.org/techniques/T1596/002/ (accessed 2026-12-12).
