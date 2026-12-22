---
title: Attack Surface Mapping
summary: Pulling OSINT, DNS, network scanning, service enumeration, web app recon, and cloud recon together into one target picture, before anything downstream acts on it.
sensitivity: public
skills:
  - ../../../skills/offensive_security/recon/map_attack_surface/SKILL.md
external:
  - path: ../methodology/rules_of_engagement_and_scoping.md
    by: author
    summary: >
      How the engagement's scope was defined; the attack surface map is checked
      against it, not the other way around.
last_verified: 2026-12-12
---

# Attack Surface Mapping

> **In short:** Every other recon article in this subdomain produces one piece of a target picture. Attack surface mapping is where those pieces — hosts, services, web applications, cloud assets, and the identity/organization facts other subdomains gathered — are assembled into a single map, checked against the scope file, and handed to whatever phase of the engagement needs it next.

[Recon methodology](recon_methodology.md)'s intelligence cycle ends in "disseminate": turning collected information into something the rest of the engagement can act on. This is that step, named as its own piece of work because it's easy to skip — a folder of scan output and WHOIS lookups isn't a map until someone connects them.

## What goes into the map

| From | What it contributes |
|---|---|
| [OSINT](osint.md) | Host and network details already exposed; search-engine and code-repository leads |
| [DNS and domain recon](dns_and_domain_recon.md) | Resolved hostnames, IP ranges, third-party SaaS/CDN dependencies |
| [Network scanning](network_scanning.md) | Live hosts, open ports |
| [Service enumeration](service_enumeration.md) | What's actually running on each open port, and its version |
| [Web app recon](web_app_recon.md) | Virtual hosts and applications sharing an IP, leaked content, exposed files |
| [Cloud recon](cloud_recon.md) | Cloud services in use, exposed storage objects |
| [OSINT for Social Engineering](../social_engineering/osint_for_social_engineering.md) | People and organizational facts a pretext or an access decision might need |

## Mapping hosts and their relationships, not just a list

MITRE ATT&CK's Discovery tactic frames two techniques that describe exactly this assembly step once there's any foothold or enumerable surface to work from. Network Service Discovery: "Adversaries may attempt to get a listing of services running on remote hosts and local network infrastructure devices, including those that may be vulnerable to remote software exploitation. Common methods to acquire this information include port, vulnerability, and/or wordlist scans."[^t1046] Remote System Discovery goes further, toward the relationships between hosts rather than each host alone: "Adversaries may attempt to get a listing of other systems by IP address, hostname, or other logical identifier on a network that may be used for Lateral Movement from the current system."[^t1018] A pre-access attack surface map is the external-facing version of the same idea: not just *what exists*, but which systems are reachable, which share infrastructure, and which depend on a third party outside the client's own control.

OWASP's testing guide makes the same point for web infrastructure specifically, and gives the reason it matters: "The complexity of interconnected and heterogeneous web infrastructure can include hundreds of web applications and makes configuration management and review a fundamental step in testing and deploying every single application. In fact it takes only a single vulnerability to undermine the security of the entire infrastructure."[^wstg-info10] Mapping the architecture — which applications sit behind which hosts, which share a database or an identity provider — is what turns an isolated-looking finding like an old admin panel into the fact that it sits on the same host as a production payment service, which is the difference between a footnote and a finding.

## Building and checking the map

1. Pull every result from the sources in the table above into one place — a single document or diagram, not separate scan outputs.
2. Group by host, then by what's shared: a hosting provider, a CDN, an identity platform, a database. Shared infrastructure is where one finding becomes many.
3. Check every item against the scope file. Anything resolved, scanned, or found that isn't in the written scope is logged and handed to the client contact, never scanned further on the assumption that "it's clearly theirs" — see [work within scope](../../../skills/offensive_security/methodology/work_within_scope/SKILL.md).
4. Rank what's worth pursuing next by what it actually exposes (a known-vulnerable version, an exposed file, an open storage bucket) rather than by how it was found.
5. Keep the map current as the engagement runs — infrastructure that was down on day one may be up by day five, and a scope amendment changes what the map is even allowed to include.

## What this hands off

A finished attack surface map is the engagement's shared reference for the phases that act on it: target and priority input for exploitation, pretext material and target lists for social engineering, and the baseline that [reporting](../reporting/README.md)'s evidence and findings sections cite back to, so a client can see exactly how each finding was reached.

## References

[^t1046]: MITRE ATT&CK, *Network Service Discovery, Technique T1046*, Enterprise Matrix. https://attack.mitre.org/techniques/T1046/ (accessed 2026-12-12).
[^t1018]: MITRE ATT&CK, *Remote System Discovery, Technique T1018*, Enterprise Matrix. https://attack.mitre.org/techniques/T1018/ (accessed 2026-12-12).
[^wstg-info10]: OWASP WSTG Team, *WSTG-INFO-10: Map Application Architecture*, OWASP Web Security Testing Guide v4.2. https://wstg.owasp.org/v4.2/4-Web_Application_Security_Testing/01-Information_Gathering/10-Map_Application_Architecture/ (accessed 2026-12-12).
