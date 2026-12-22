---
name: scan_network
description: >
  Discover live hosts and open ports in a scoped IP range: host discovery,
  port scanning technique choice, and active DNS/subdomain enumeration. Use
  after passive recon has narrowed a range, before service enumeration.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/recon/recon_methodology.md
  - ../../../../wiki/offensive_security/recon/dns_and_domain_recon.md
  - ../../../../wiki/offensive_security/recon/network_scanning.md
external: []
---

# Scan Network

**Use this when:** a passive recon pass ([run_osint](../run_osint/SKILL.md)) has produced a list of in-scope hosts or IP ranges and the engagement needs to confirm what's live and what's listening.

## Rules
- **Only against hosts and ranges named in the written scope** ([work_within_scope](../../methodology/work_within_scope/SKILL.md)). Active scanning is attributable; it stops at the scope's edge.
- Run host discovery before port scanning — don't spend scan time on addresses that never answer.
- Default to a TCP SYN scan where raw-socket privileges are available; fall back to a full connect scan (3ndG4me's [Gortscanner](https://github.com/3ndG4me/Gortscanner) or [Simple-Port-Scanner](https://github.com/3ndG4me/Simple-Port-Scanner)) where they aren't.
- **Evasion techniques (fragmentation, decoys, timing changes) are a deliberate choice against the rules of engagement, never a default.** State the reason in the engagement log when one is used.
- Pace scans to what the scope file and ROE allow; "thousands of ports per second" is a lab default, not an engagement default.
- Active subdomain enumeration (brute-forcing hostnames against the target's own nameservers) follows the same scope and pacing rules as port scanning — it's a query the target's own infrastructure answers.

## Steps
1. Confirm the IP range or host list is named in the written scope.
2. Run host discovery across the range to find live addresses before scanning any ports.
3. Choose scan technique by privilege level and stealth requirement: SYN scan (needs raw sockets) or connect scan (Gortscanner/Simple-Port-Scanner, no special privileges needed).
4. Scan the full port range agreed in scope, or the subset the engagement's time budget allows, logging every open port per host.
5. If DNS passive sources ([run_osint](../run_osint/SKILL.md)) didn't find a hostname, consider active subdomain enumeration against the target's own nameservers — still subject to scope and logged the same as a port scan.
6. Hand the live-host and open-port list to [enumerate_services](../enumerate_services/SKILL.md).

## Decisions
- If a host resolves to an IP outside the written range, or shows signs of belonging to a different owner (shared hosting, CDN) → stop scanning it and flag it to the client contact.
- If the scope requires stealth against detection controls → choose evasion techniques deliberately and record them, rather than scanning at default speed and settings.
- If raw-socket privileges aren't available on the scanning host → use a connect-scan tool instead of skipping the port.
- If unsure → grill the maintainer.
