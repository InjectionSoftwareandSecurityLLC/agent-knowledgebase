---
sensitivity: public
---

# Recon

Procedures for the technology-layer recon phase of an authorized engagement: gathering public intelligence, scanning and enumerating a scoped network, and assembling the results into one target picture.

| Skill | What it's for |
|---|---|
| [run_osint](run_osint/SKILL.md) | Gather public intelligence on hosts, networks, and domains, with no interaction with target infrastructure. |
| [scan_network](scan_network/SKILL.md) | Host discovery and port scanning in a scoped range (Gortscanner, Simple-Port-Scanner). |
| [enumerate_services](enumerate_services/SKILL.md) | Identify what's running on each open port (Mongo-Scanner; the CVE-2020-3452 ASA file-enumeration scanner). |
| [observe_target_dialogue](observe_target_dialogue/SKILL.md) | Passively capture raw banners, handshakes, and prompt order before scripting against an interactive service. |
| [map_attack_surface](map_attack_surface/SKILL.md) | Assemble every recon result into one target picture, checked against scope. |

Background for this subdomain is in its [wiki](../../../wiki/offensive_security/recon/README.md).
