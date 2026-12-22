---
name: enumerate_services
description: >
  Identify what's actually running on each open port found by network
  scanning: banner grabbing, Nmap version detection, and purpose-built
  enumerators (Mongo-Scanner; the CVE-2020-3452 ASA file-enumeration
  scanner). Use once ports are known open, before deciding what's worth
  testing further.
sensitivity: public
wiki:
  - ../../../../wiki/offensive_security/recon/recon_methodology.md
  - ../../../../wiki/offensive_security/recon/service_enumeration.md
  - ../../../../wiki/offensive_security/recon/web_app_recon.md
external: []
---

# Enumerate Services

**Use this when:** [scan_network](../scan_network/SKILL.md) has produced a list of open ports and the engagement needs to know what's actually listening on each one, by name and version.

## Rules
- **Only against hosts/ports named in the written scope** ([work_within_scope](../../methodology/work_within_scope/SKILL.md)).
- Don't trust the well-known port number alone — confirm with a banner grab or version probe; services get moved to unusual ports deliberately and accidentally.
- Prefer a general version-detection pass (Nmap `-sV`) first to survey everything found, then a purpose-built enumerator (e.g. 3ndG4me's [Mongo-Scanner](https://github.com/3ndG4me/Mongo-Scanner)) for anything that deserves closer, protocol-native confirmation.
- A scanner that exploits a known CVE to enumerate exposed files, such as 3ndG4me's [CVE-2020-3452-Exploit](https://github.com/3ndG4me/CVE-2020-3452-Exploit) against Cisco ASA/FTD, is still only reading files — but it is actively exploiting a vulnerability to do so, so it runs only where the scope and ROE explicitly cover that kind of probing against that appliance.
- For web services, also enumerate what shares the host: non-standard ports and virtual hosts can expose applications a plain port scan won't surface as "the" web app.
- Record version strings exactly as returned; a version used later to check against a CVE database must be accurate.

## Steps
1. Confirm the host/port is named in the written scope.
2. Run a general version-detection scan against every open port to get an initial name-and-version identification.
3. For any hit worth confirming precisely, use a protocol-native tool against that specific service (e.g. Mongo-Scanner for MongoDB) rather than relying on the banner alone.
4. For web ports, enumerate virtual hosts and non-standard-port applications sharing the same host, and review robots.txt/sitemap and page content for leaked internal detail ([web_app_recon](../../../../wiki/offensive_security/recon/web_app_recon.md)).
5. If a service matches a known, specific vulnerability the scope covers testing (e.g. CVE-2020-3452 on an ASA appliance), run the matching enumerator and save its output to the engagement workspace, never this knowledgebase.
6. Hand identified services, versions, and exposed files to [map_attack_surface](../map_attack_surface/SKILL.md).

## Decisions
- If a service's version can't be confirmed from a banner alone → try a protocol-native probe before guessing from the port number.
- If a vulnerability-specific scanner would exploit something beyond simple file read (write, code execution) → that's exploitation, not recon; stop and hand off per [methodology](../../methodology/README.md).
- If a web host answers differently for different Host headers → enumerate the virtual hosts before concluding what's running there.
- If unsure → grill the maintainer.
