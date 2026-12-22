---
sensitivity: public
---

# Network Defense

How to divide a network into zones, protect the web edge, filter DNS and egress traffic, stop email domain spoofing, and find what you expose. The matching how-to skills are in [skills/defensive_security/network_defense](../../../skills/defensive_security/network_defense/README.md).

| Article | What it explains |
|---|---|
| [Network Segmentation](network_segmentation.md) | Zones for a home lab, VPS and cloud account, default deny, the mesh VPN as the admin path, and keeping databases and model servers off public interfaces |
| [Web Application Firewalls and Edge Protection](web_application_firewalls.md) | Reverse proxies, ModSecurity v3 (under OWASP) and Coraza with OWASP CRS, rate limiting, CrowdSec vs. fail2ban, Cloudflare/AWS WAF, paranoia-level tuning, and tool maturity |
| [Protective DNS and Egress Filtering](protective_dns_and_egress.md) | Protective recursive DNS (Quad9, Cloudflare, NextDNS, CISA/NCSC PDNS, AdGuard Home, Pi-hole, Unbound), NRD blocking, DNS logging, DoH bypasses, and server egress allowlists |
| [Email Domain Protection](email_domain_protection.md) | SPF, DKIM, DMARC to `p=reject` under RFC 9989, aggregate reporting (`parsedmarc` and hosted analyzers), MTA-STS, TLS-RPT, optional BIMI, and Null MX for parked domains |
| [Attack Surface Management](attack_surface_management.md) | Inventory, external scanning of your own IPs, Shodan, certificate transparency, cloud security groups, and the Docker and ufw trap |
