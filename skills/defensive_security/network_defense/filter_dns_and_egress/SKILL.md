---
name: filter_dns_and_egress
description: >
  Configure protective DNS (Quad9, Cloudflare for Families/Gateway, NextDNS,
  CISA/NCSC PDNS, AdGuard Home, Pi-hole + Unbound) and server/container egress
  allowlists, enable DNS query logging, block newly registered domains, and
  prevent DoH/DoT bypass. Use when securing laptops, home labs, servers, or
  containers against malware callbacks and unauthorized outbound traffic.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/network_defense/protective_dns_and_egress.md
external: []
---

# Filter DNS and Egress

**Use this when:** configuring DNS resolvers for a team, home lab, or server fleet, or restricting outbound network connections from servers, containers, or agent workloads.

## Rules
- Never leave servers or containers with unrestricted outbound (`0.0.0.0/0` egress) when they only need named APIs or internal databases.
- Point every device and host at a protective recursive DNS resolver; do not rely on ISP defaults.
- Block direct outbound UDP/TCP port 53 and TCP/UDP port 853 (DoT/DoQ) at the firewall except from your authorized DNS forwarders.
- Enforce your chosen DoH endpoint via OS/MDM or browser policy, and block known public DoH domains/IPs so browsers cannot silently bypass filtering.
- Log DNS queries (and blocked responses) with host/DHCP attribution, and ship alerts on blocked lookups to monitoring ([security_logging](../../detection_and_monitoring/security_logging/SKILL.md)).
- Keep internal split-horizon domain names on local resolvers; never leak private zone names to public cloud DNS resolvers.
- If DNS query privacy is sensitive, self-host (`AdGuard Home` or `Pi-hole` + `Unbound`) or pick a provider with explicit zero-logging or regional storage commitments.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Protective DNS (zero-infra / laptops) | Quad9 (`9.9.9.9` / `dns.quad9.net`) | Cloudflare `1.1.1.2`, NextDNS, Cloudflare Gateway | Quad9 & `1.1.1.2` free, no account; NextDNS free to 300k queries/mo (adds NRD blocking, log region choice); Gateway free tier adds custom policies; third-party sees queried hostnames |
| Protective DNS (eligible public sector) | CISA PDNS (US) or UK NCSC PDNS | — | Free for eligible US federal/critical-infra or UK public-sector orgs; includes government threat feeds and SIEM integration |
| Self-hosted DNS sinkhole & recursive resolver | AdGuard Home or Pi-hole + Unbound | Unbound alone (RPZ), `dnscrypt-proxy` | Free, OSS (GPL-3.0 / EUPL-1.2 / BSD-3-Clause / ISC); keeps all query logs local; pair Pi-hole with local Unbound or encrypted upstream |
| Host / cloud egress allowlists | `nftables` / `ufw` (Linux) or AWS Security Group egress rules | OPNsense / pfSense outbound rules | Built-in / free; replace AWS default `0.0.0.0/0` outbound rule with peer SGs or explicit CIDRs |
| Container / Kubernetes egress allowlists | Kubernetes `NetworkPolicy` | Cilium (`CiliumNetworkPolicy` `toFQDNs`) | Apache-2.0 (Cilium); `toFQDNs` binds egress rules to allowed domain names instead of static IPs |

## Steps
1. Choose the protective DNS tier:
   - Laptops / small remote team: configure DoH/DoT to `Quad9` (`https://dns.quad9.net/dns-query`) or `NextDNS` (enable Threat Intelligence Feeds and Newly Registered Domains blocking).
   - Home lab / office LAN: deploy `AdGuard Home` or `Pi-hole` + local `Unbound` on the router/DNS host and hand out its IP via DHCP.
2. Lock down DNS bypasses at the router or host firewall: allow UDP/TCP 53 and TCP/UDP 853 outbound only from the designated resolver(s); drop all other outbound 53/853; add an RPZ/blocklist for public DoH endpoints and push browser DoH policy via MDM/GPO.
3. Turn on DNS query logging (`dnstap` or resolver query logs) and retain DHCP leases or container metadata so blocked queries map to a specific host.
4. For each server and container tier, write an egress allowlist (required ports and destinations only: NTP 123, package/OS mirrors, backup target, and explicit upstream APIs).
5. Apply the egress allowlist in `nftables`/`ufw` (`default deny outgoing`), AWS Security Groups (remove the default `0.0.0.0/0` outbound rule), or Kubernetes `NetworkPolicy` / Cilium `toFQDNs`.
6. Verify from a workload shell: confirm `dig` to a test-blocked domain fails, `dig @8.8.8.8` is blocked by the firewall, and `curl` to an unapproved external IP times out.

## Decisions
- If a newly launched vendor or tool domain is blocked by NRD filtering → verify the domain age/owner and add it to the resolver's explicit allowlist rather than disabling NRD blocking.
- If a workload handles untrusted inbound input (email/webhook AI agents) → enforce strict egress allowlists ([segment_network](../segment_network/SKILL.md)).
- If a third-party SaaS API rotates IPs frequently on AWS or Kubernetes → route through an outbound proxy or Cilium `toFQDNs` rather than opening `0.0.0.0/0:443`.
- If unsure → grill the maintainer.
