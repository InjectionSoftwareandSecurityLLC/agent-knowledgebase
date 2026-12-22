---
name: run_osint
description: >
  Gather open-source intelligence on a target's hosts, networks, and domains
  from public sources only, with no interaction with target-controlled
  infrastructure. Use at the start of a recon phase, before any active
  scanning, to narrow what active steps actually need to touch.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/recon/recon_methodology.md
  - ../../../../wiki/offensive_security/recon/osint.md
  - ../../../../wiki/offensive_security/recon/dns_and_domain_recon.md
external: []
---

# Run OSINT

**Use this when:** an engagement's recon phase is starting, or a new domain/IP range has appeared in scope and needs its public footprint mapped before anything active runs against it.

## Rules
- **Only against targets named in the engagement's written scope** ([work_within_scope](../../methodology/work_within_scope/SKILL.md)). A domain or IP found during OSINT that isn't named is a lead for the client, never a target.
- **Passive only here.** Nothing in this skill sends a request to target-controlled infrastructure — reading a third party's record of the target is fine; querying the target's own servers directly is active and belongs to [scan_network](../scan_network/SKILL.md) or [dns_and_domain_recon](../../../../wiki/offensive_security/recon/dns_and_domain_recon.md)'s active-DNS section.
- Collected intelligence stays in the engagement workspace, never in this knowledgebase — only the abstracted method comes back here.
- Use more than one search engine and more than one passive-DNS/WHOIS source; coverage varies by provider.
- Flag anything independently reportable (an exposed credential, a leaked internal document) immediately rather than holding it for the final report.

## Steps
1. Confirm the target domains, IP ranges, and organization are named in the written scope before collecting anything about them.
2. Query passive-DNS and WHOIS sources for the named domains and any IP ranges they resolve into; note every hostname, nameserver, and registered IP block found.
3. Search multiple search engines (not just one provider) using operator syntax (`site:`, `inurl:`, `intitle:`, `intext:`) for exposed configuration, credentials, or internal documents under the target's domains.
4. Search public code repositories for the organization's or its employees' public code, looking for internal tool names, hostnames, or accidentally committed secrets.
5. Pull administrative and host details (OS hints, tech stack, hiring-page infrastructure mentions) that bear on what later active steps will need to check.
6. Cross-check every fact against a second source before relying on it, and log what was found, where, and when, so it can feed [map_attack_surface](../map_attack_surface/SKILL.md) and the eventual report.

## Decisions
- If an IP range or domain turns up that isn't in the written scope → log it as a finding for the client, don't scan or resolve it further on the assumption it's theirs.
- If a source only returns a search-result summary that can't be independently confirmed → treat it as a lead, not a fact, until a second source backs it up.
- If an OSINT result overlaps with social-engineering targeting (employee names, roles) → hand it to [develop_target_osint](../../social_engineering/develop_target_osint/SKILL.md) rather than duplicating the work here.
- If unsure → grill the maintainer.
