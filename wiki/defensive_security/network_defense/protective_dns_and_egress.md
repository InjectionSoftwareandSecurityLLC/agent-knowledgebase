---
title: Protective DNS and Egress Filtering
summary: "How recursive DNS filtering (Quad9, Cloudflare, NextDNS, CISA/NCSC PDNS, Pi-hole, AdGuard Home, Unbound) and server egress allowlists stop malware callbacks, newly registered phishing domains, and data exfiltration, plus DNS logging and DoH bypass controls."
sensitivity: public
skills:
  - ../../../skills/defensive_security/network_defense/filter_dns_and_egress/SKILL.md
external:
  - path: ../../engineering/infrastructure/dns.md
    by: author
    summary: >
      How stub, recursive, and authoritative DNS resolvers work, TTLs, and
      record types; this article covers security filtering and egress policy.
last_verified: 2026-12-21
---

# Protective DNS and Egress Filtering

> **In short:** Nearly every phishing click, malware beacon, and outbound webhook starts with a DNS lookup. Point workstations, home networks, and servers at a protective recursive resolver that blocks known malicious and newly registered domains and logs queries, enforce network egress allowlists on servers and containers so compromised workloads cannot bypass DNS by dialing raw IP addresses, and block unauthorized external DoH/DoT resolvers so browsers cannot route around your DNS controls.

In [network segmentation](network_segmentation.md), inbound rules limit who can reach your services. Outbound (*egress*) traffic is the other half of the boundary: NIST SP 800-41 Rev. 1 treats ingress and egress filtering as separate jobs and notes that outbound rules stop a compromised host from calling out to an attacker or attacking others.[^nist-41] Filtering at the DNS layer catches domain-based threats across laptops, phones, and servers with minimal friction; network-level egress allowlists lock down servers and containers that only need to reach a short list of APIs.

## What protective DNS does

NIST SP 800-81 Rev. 3 (March 2026) reframes DNS from basic plumbing into an active security layer, recommending that organizations employ protective DNS wherever technically feasible to block malicious traffic in real time, enforce policy categories, and produce query and response logs for incident response.[^nist-81r3]

When a client asks a protective recursive resolver for a domain on its threat or policy feed—typically implemented via Response Policy Zones (RPZs)—the resolver refuses to return the real IP address, returning `NXDOMAIN` or a sinkhole address instead.[^ncsc-pdns][^nist-81r3] Because recursive resolution happens before any TCP or TLS handshake, protective DNS stops the connection across browsers, CLI tools, IoT devices, and background jobs alike.[^pihole-readme][^adguard-readme]

**Newly registered domains (NRDs).** Attackers routinely register fresh domains hours before launching a phishing or malware campaign, before static blocklists catch up. Managed resolvers such as NextDNS include a specific toggle for newly registered domains alongside domain-generation-algorithm (DGA) and threat-intelligence feeds.[^nextdns-home] Blocking NRDs cuts phishing exposure sharply, at the cost of occasional false positives on brand-new legitimate services that you add to an allowlist.

## Public, government, and self-hosted resolvers

### Public and managed cloud resolvers

- **Quad9.** A non-profit recursive resolver that enables malware blocking and DNSSEC validation by default on `9.9.9.9` and `149.112.112.112` (IPv6 `2620:fe::fe` and `2620:fe::9`), with DoH (`https://dns.quad9.net/dns-query`) and DoT (`tls://dns.quad9.net`).[^quad9-addr] It requires no account and is free for any network; `9.9.9.10` disables blocking if you need to test a false positive.[^quad9-addr]
- **Cloudflare 1.1.1.1 for Families and Zero Trust Gateway.** For zero-config blocking without an account, `1.1.1.2` / `1.0.0.2` blocks malware and phishing, while `1.1.1.3` / `1.0.0.3` adds adult content filtering.[^cf-families] For teams wanting custom allow/block policies, category filters, and query logs, Cloudflare Gateway layers policy enforcement onto the resolver.[^cf-gw]
- **NextDNS.** A managed DNS firewall supporting threat feeds, DGA detection, NRD blocking, per-profile allowlists, and selectable log retention (from one hour to two years, or logs disabled) and storage regions (United States, European Union, United Kingdom, or Switzerland).[^nextdns-home] Its Free plan covers 300,000 queries per month—after which it falls back to non-blocking DNS resolution rather than breaking connectivity—with Pro at $1.99/month and Business at $19.90/month per 50 employees.[^nextdns-price]
- **Government Protective DNS (CISA and UK NCSC).** Eligible organizations can use national programs at no cost. The UK NCSC's Protective DNS (PDNS) is a free recursive resolver mandated for central government departments and available to eligible public-sector organizations, returning block telemetry that can feed Microsoft Sentinel or Splunk.[^ncsc-pdns] In the United States, CISA operates a Protective DNS service for Federal Civilian Executive Branch agencies and eligible critical infrastructure partners (referenced in NIST SP 800-81r3).[^nist-81r3]

### Self-hosted resolvers and sinkholes

- **AdGuard Home.** A self-hosted network-wide DNS server written in Go that supports encrypted upstream and downstream DNS (DoH, DoT, DoQ), per-client rules, access controls for who may query the server, and running without root privileges.[^adguard-readme] Its README notes that AdGuard Home collects no usage statistics and contacts no external web services unless configured to do so.[^adguard-readme]
- **Pi-hole.** A widely deployed Linux DNS sinkhole with a web dashboard and optional DHCP server.[^pihole-readme] Pair Pi-hole with a local validating resolver such as **Unbound** (or an encrypted upstream via `dnscrypt-proxy`) so queries stay inside your control rather than leaking to an ISP.[^unbound-readme][^dnscrypt-readme]
- **Unbound.** NLnet Labs' validating, recursive, caching DNS resolver supports DNSSEC validation, QNAME minimization (sending only the minimum label needed at each step of iterative resolution), and RPZ blocklists directly on Linux servers.[^unbound-readme][^nist-81r3]

## How to choose

| Use case | Default choice | Why |
|---|---|---|
| Developer laptop, small team, zero infrastructure | Quad9 (`9.9.9.9` / DoH) or NextDNS | Immediate malware/phishing blocking; NextDNS adds NRD blocking and query logs |
| Home lab or office LAN | AdGuard Home or Pi-hole + local Unbound | Full local query visibility, per-device rules, no third-party query log exposure |
| SaaS team with remote staff and SIEM needs | NextDNS Business or Cloudflare Zero Trust Gateway | Roaming DoH endpoints with central allowlists and exported logs |
| Eligible US federal / UK public sector | CISA PDNS or NCSC PDNS | Government threat feeds, roaming clients, no cost to eligible orgs |

**Confidentiality caveat.** Routing queries to any third-party cloud resolver reveals every hostname your team and servers look up, including internal service names if split-horizon DNS is misconfigured. Keep internal zones strictly on internal resolvers, and choose a self-hosted resolver or a provider with explicit zero-logging or data-residency commitments when query privacy matters.[^nist-81r3][^nextdns-home]

## DNS logging and attribution

DNS logs are one of the cheapest early-warning feeds in [security logging](../detection_and_monitoring/security_logging_and_monitoring.md). NIST SP 800-81r3 recommends capturing both current and historical DNS traffic for digital forensics and incident response, using efficient formats such as `dnstap`, and always logging queries and responses for domains classified as malicious or unauthorized.[^nist-81r3] To keep SIEM volume manageable, NIST notes you can drop known-safe internal zones before SIEM ingestion while keeping complete raw logs for forensics, and stresses retaining DHCP lease history so an IP address in a DNS log maps back to the exact endpoint.[^nist-81r3]

## The encrypted DNS (DoH) bypass problem

Encrypted DNS—DoT (TCP port 853), DoH (TCP/UDP port 443), and DoQ (UDP port 853)—protects query confidentiality on untrusted networks.[^nist-81r3] The operational catch is that modern browsers and applications often embed their own application-layer stub resolvers using public DoH endpoints, which bypasses the OS resolver and any local protective DNS server.[^nist-81r3]

NIST SP 800-81r3 section 4.2.2 sets out the fix when you enforce central DNS filtering:[^nist-81r3]

1. **Block direct port 53.** Drop outbound UDP/TCP port 53 from endpoints to the internet, allowing it only from your authorized recursive forwarders.
2. **Block unauthorized DoT and DoQ.** Drop outbound TCP port 853 and UDP port 853 except to your chosen upstream resolver.
3. **Constrain DoH.** Because DoH shares port 443 with normal HTTPS traffic, block known public DoH resolver domains via your local RPZ and block dedicated public DoH resolver IPs at the firewall.
4. **Configure endpoints centrally.** Use MDM or browser policies so browsers use your designated DoH endpoint rather than falling back silently to an unmonitored public resolver.

## Server and container egress allowlists

Protective DNS blocks malicious domain names, not raw IP connections. A compromised container or server running an inbound webhook or LLM agent ([inbound agent defense](../ai_defense/inbound_agent_defense.md)) can open a socket directly to `198.51.100.42:443` and bypass DNS entirely.

For servers and workload subnets, combine protective DNS with an **egress allowlist**:

- **Linux host (`nftables` / `ufw`).** Set default-deny outbound on workload hosts or namespaces and permit only your DNS forwarder, NTP (`udp/123`), package/OS update mirrors, and the exact APIs or database ports the workload needs.
- **Cloud (AWS).** A new AWS security group allows all outbound traffic by default; replace that `0.0.0.0/0` egress rule on sensitive workload and database tiers with explicit rules referencing peer security groups or required destination prefixes ([network segmentation](network_segmentation.md)). Where a service must call third-party SaaS APIs by hostname, route egress through an outbound HTTP proxy or managed firewall that filters by SNI/Host rather than opening `0.0.0.0/0:443`.
- **Kubernetes.** Use `NetworkPolicy` egress rules, or an eBPF dataplane such as **Cilium**, which enforces L3–L7 policies including DNS-aware rules (`toFQDNs`) so pods can resolve and connect only to allowlisted hostnames.[^cilium-readme]

The script below validates a service egress manifest against a default-deny baseline, flagging wildcard outbound rules and unapproved direct-IP entries.

<!-- check: run -->
```python
MANIFEST = {
    "billing-worker": ["api.stripe.com:443", "db.internal:5432"],
    "email-agent": ["0.0.0.0/0:443", "198.51.100.5:8080"],
}
APPROVED_RAW_IPS = set()


def check_egress(manifest):
    findings = []
    for svc, targets in manifest.items():
        for t in targets:
            host = t.rsplit(":", 1)[0]
            if host in ("0.0.0.0/0", "::/0", "*"):
                findings.append(f"{svc}: wildcard egress {t}")
            elif all(c.isdigit() or c == "." for c in host) and host not in APPROVED_RAW_IPS:
                findings.append(f"{svc}: unapproved raw IP egress {t}")
    return findings


for line in check_egress(MANIFEST):
    print("FAIL", line)
```

Output:

<!-- check: output -->
```
FAIL email-agent: wildcard egress 0.0.0.0/0:443
FAIL email-agent: unapproved raw IP egress 198.51.100.5:8080
```

## Tool landscape and maturity (as of 2026-12)

| Tool | What it is | License | Maintainer | Maturity (as of 2026-12) |
|---|---|---|---|---|
| Quad9[^quad9-addr] | Non-profit protective recursive DNS (malware blocking + DNSSEC) | Free service (non-profit) | Quad9 Foundation | Active; global anycast service |
| Cloudflare 1.1.1.2 / Gateway[^cf-families][^cf-gw] | Public malware-blocking DNS and managed Zero Trust DNS policy | Proprietary (free tier available) | Cloudflare | Commercial SaaS; active |
| NextDNS[^nextdns-home][^nextdns-price] | Cloud DNS firewall with NRD blocking and configurable logs | Proprietary (free up to 300k queries/mo) | NextDNS Inc. | Commercial SaaS; active |
| UK NCSC PDNS[^ncsc-pdns] | Protective recursive DNS for eligible UK public-sector orgs | Free service (government) | UK NCSC (with Cloudflare/Accenture) | Active; mandated for central UK govt |
| AdGuard Home[^adguard-readme] | Self-hosted DNS sinkhole with DoH/DoT/DoQ and per-client ACLs | GPL-3.0 | AdGuard | Active; `v1.0.3` (2026-12-21), not archived |
| Pi-hole[^pihole-readme] | Self-hosted Linux DNS sinkhole and optional DHCP server | EUPL-1.2 | Pi-hole LLC / community | Active; `v6.7` (2026-12-20), not archived |
| Unbound[^unbound-readme] | Validating, recursive, caching DNS resolver (DNSSEC, QNAME min, RPZ) | BSD-3-Clause | NLnet Labs | Active; `release-1.26.3` (2026-12-09), not archived |
| dnscrypt-proxy[^dnscrypt-readme] | Local encrypted DNS forwarder with blocklists and query logging | ISC | DNSCrypt / Frank Denis | Active; `2.1.22` (2026-12-17), not archived |
| Cilium[^cilium-readme] | eBPF Kubernetes networking and L3–L7 DNS-aware egress enforcement | Apache-2.0 | CNCF / Cilium | Active; `v1.20.6` (2026-12-17), not archived |

## Common traps

- **Relying on DNS filtering without blocking port 53/853/DoH.** Browsers or malware hardcoded to `8.8.8.8` or public DoH silently bypass your protective resolver.
- **Skipping egress firewalls on servers.** Malware and SSRF payloads that connect by IP address never issue a DNS query.
- **Leaving AWS security group egress at `0.0.0.0/0` on data and agent tiers.** An outbound rule to everywhere turns any RCE or prompt-injected tool call into an exfiltration path.
- **Logging DNS without DHCP/asset attribution.** Knowing that `10.0.4.27` queried a C2 domain last Tuesday is useless if you do not log which host held that lease.
- **Forwarding internal split-horizon names upstream.** Never send private `.internal` or corporate subdomains out to public cloud resolvers.

## Further reading

- [NIST SP 800-81 Rev. 3](https://csrc.nist.gov/pubs/sp/800/81/r3/final) (March 2026), sections 2.1 (Protective DNS and DFIR logging) and 4.2 (Encrypted DNS and restricting public providers).
- [DNS](../../engineering/infrastructure/dns.md) for authoritative vs. recursive roles and TTL behavior.
- [Network segmentation](network_segmentation.md) for isolating zones and data tiers.

## References

[^nist-41]: K. Scarfone and P. Hoffman, *Guidelines on Firewalls and Firewall Policy*, NIST SP 800-41 Rev. 1, September 2009. https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-41r1.pdf (accessed 2026-12-21).
[^nist-81r3]: NIST, *SP 800-81 Rev. 3, Secure Domain Name System (DNS) Deployment Guide*, March 2026, sections 2.1 and 4.2. https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-81r3.pdf (accessed 2026-12-21).
[^ncsc-pdns]: UK National Cyber Security Centre, *Protective Domain Name Service (PDNS)*, reviewed 2024-09-17. https://www.ncsc.gov.uk/information/pdns (accessed 2026-12-21).
[^pihole-readme]: Pi-hole Contributors, *pi-hole/pi-hole* README and LICENSE (`EUPL-1.2`, `v6.7`, 2026-12-20). https://raw.githubusercontent.com/pi-hole/pi-hole/master/README.md (accessed 2026-12-21).
[^adguard-readme]: AdGuard, *AdguardTeam/AdGuardHome* README (`GPL-3.0`, `v1.0.3`, 2026-12-21). https://raw.githubusercontent.com/AdguardTeam/AdGuardHome/master/README.md (accessed 2026-12-21).
[^nextdns-home]: NextDNS, *NextDNS Features*. https://nextdns.io/ (accessed 2026-12-21).
[^nextdns-price]: NextDNS, *Pricing*. https://nextdns.io/pricing (accessed 2026-12-21).
[^quad9-addr]: Quad9, *Service Addresses & Features*. https://www.quad9.net/service/service-addresses-and-features/ (accessed 2026-12-21).
[^cf-families]: Cloudflare, *Set up Cloudflare 1.1.1.1 resolver (1.1.1.1 for Families)*, Cloudflare Docs. https://developers.cloudflare.com/1.1.1.1/setup/ (accessed 2026-12-21).
[^cf-gw]: Cloudflare, *DNS policies*, Cloudflare One Docs. https://developers.cloudflare.com/cloudflare-one/policies/gateway/dns-policies/ (accessed 2026-12-21).
[^unbound-readme]: NLnet Labs, *NLnetLabs/unbound* README (`BSD-3-Clause`, `release-1.26.3`, 2026-12-09). https://raw.githubusercontent.com/NLnetLabs/unbound/master/README.md (accessed 2026-12-21).
[^dnscrypt-readme]: DNSCrypt, *DNSCrypt/dnscrypt-proxy* README (`ISC`, `2.1.22`, 2026-12-17). https://raw.githubusercontent.com/DNSCrypt/dnscrypt-proxy/master/README.md (accessed 2026-12-21).
[^cilium-readme]: Cilium Project, *cilium/cilium* README (`Apache-2.0`, `v1.20.6`, 2026-12-17). https://raw.githubusercontent.com/cilium/cilium/main/README.rst (accessed 2026-12-21).
