---
name: audit_exposure
description: >
  Find what you yourself expose to the internet: an asset inventory, an
  external port scan of your own IPs, Shodan and Censys lookups, certificate
  transparency for forgotten subdomains, cloud security groups, and the
  Docker-publishes-past-ufw trap. Use before launch, after infrastructure
  changes, and on a schedule. Own assets only.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/network_defense/attack_surface_management.md
  - ../../../../wiki/defensive_security/network_defense/network_segmentation.md
external:
  - path: ../../../offensive_security/SKILL.md
    by: author
    summary: >
      The red-team domain router. Linked only for the attacker's view of
      reconnaissance; this skill covers your own assets.
---

# Audit Your Exposure

**Use this when:** launching, adding a service or host, changing a firewall or compose file, or doing the routine (weekly) exposure check.
## Rules
- Scan only addresses you own. Never scan others; check your provider's rules on scanning your own instances.
- Scan from outside your network; an internal scan shows what the host believes.
- Scan all 65,535 TCP ports and the common UDP ports, IPv4 and IPv6. Nmap's default is the top 1,000.
- Keep an allow list of expected public ports per address; anything else is a finding.
- `ufw status` is not proof on a Docker host: verify from outside.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| External port & service scan (own IPs) | `nmap` (`-sS -p-`, `-sU`) | `naabu` (fast TCP port discovery), `masscan` (high-rate own ranges only) | `nmap` NPSL-0.95 (free internal use); `naabu` MIT (ProjectDiscovery, active); `masscan` AGPL-3.0 (can saturate small links—cap `--rate`) |
| Subdomain & HTTP probing (own domains) | `crt.sh` + `subfinder` + `httpx` | `reNgine` (self-hosted ASM dashboard) | `crt.sh` free web/Postgres CT search; `subfinder`/`httpx` MIT (passive + HTTP probing); `reNgine` GPL-3.0 (`v3.0.1`, active) for scheduled multi-asset tracking |
| Passive internet-exposure monitoring | Shodan + Censys | ZoomEye | Free lookup tiers / paid Monitor alerts; passive queries check what internet scanners already indexed without probing your hosts |
| Host socket & cloud rule inspection | `ss -ltunp` + `aws ec2 describe-security-groups` | Cloud config auditors | Built-in CLI; run per region and account |

## Steps
1. Update the inventory: hosts, IPs, domains, cloud accounts, router forwards, owner and expected ports.
2. From an outside host: `nmap -sS -p- --open -oX tcp.xml <your-ip>` and `nmap -sU --top-ports 50 --open -oX udp.xml <your-ip>`.
3. Diff open ports against the allow list (script in the paired article).
4. On each host: `sudo ss -ltunp`; anything on `0.0.0.0` or `[::]` needs a reason.
5. Look up each public IP in Shodan and Censys; set up Shodan Monitor if you use it.
6. Search your domain on a certificate transparency search (crt.sh); add, remove or lock down every name found.
7. Check DNS for CNAMEs to services you stopped using (dangling records).
8. Cloud: list security-group rules open to `0.0.0.0/0`; repeat per region and account; check public buckets ([secure_cloud_account](../../hardening/secure_cloud_account/SKILL.md)).
9. Docker: any `0.0.0.0:PORT->` in `docker ps` for a non-public service → bind to `127.0.0.1` or stop publishing.
10. Fix, re-scan, record the date. Schedule it.

## Decisions
- If an unexpected port is open → close at the source (compose file, service bind), then firewall; do not only add a firewall rule.
- If a subdomain is unknown → treat as exposure: identify the owner, then remove or secure it.
- If a database or model server answers from outside → treat as an incident candidate: check logs ([respond_to_security_incident](../../incident_response/respond_to_security_incident/SKILL.md)).
- If you want the attacker's view → [security recon](../../../offensive_security/SKILL.md), authorized targets only.
- If unsure → grill the maintainer.
