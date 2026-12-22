---
sensitivity: public
---

# Network Defense

Procedures for dividing networks into zones, hardening the web edge, filtering DNS and egress traffic, protecting email domains from spoofing, and finding what you expose to the internet. The explanations are in [wiki/defensive_security/network_defense](../../../wiki/defensive_security/network_defense/README.md).

| Skill | Use when |
|---|---|
| [segment_network](segment_network/SKILL.md) | Laying out or reviewing zones, firewall rules, the mesh VPN policy, security groups, or where a database or model server listens |
| [protect_web_edge](protect_web_edge/SKILL.md) | Putting a reverse proxy, rate limits, CrowdSec/fail2ban, an OWASP CRS WAF, or Cloudflare/AWS WAF in front of a web app or API |
| [filter_dns_and_egress](filter_dns_and_egress/SKILL.md) | Setting up protective DNS, DNS logging, DoH/DoT bypass controls, or server and container egress allowlists |
| [protect_email_domain](protect_email_domain/SKILL.md) | Publishing SPF, DKIM, DMARC (`p=reject`), MTA-STS, TLS-RPT, or Null MX for sending and parked domains |
| [audit_exposure](audit_exposure/SKILL.md) | Checking, from outside, what your own IPs, domains, cloud rules and Docker ports expose |
