---
title: Recon Methodology
summary: Passive versus active reconnaissance, and the intelligence cycle that organizes a recon phase so it feeds the rest of an authorized engagement rather than becoming noise.
sensitivity: public
skills:
  - ../../../skills/offensive_security/recon/run_osint/SKILL.md
  - ../../../skills/offensive_security/recon/scan_network/SKILL.md
  - ../../../skills/offensive_security/recon/enumerate_services/SKILL.md
  - ../../../skills/offensive_security/recon/map_attack_surface/SKILL.md
external:
  - path: ../methodology/rules_of_engagement_and_scoping.md
    by: author
    summary: >
      How an engagement's scope file and rules of engagement are written and checked;
      recon never starts without one.
  - path: ../../../skills/offensive_security/methodology/work_within_scope/SKILL.md
    by: author
    summary: >
      The permission-to-act gate: read the scope file first, act only inside it.
      Every active-recon skill in this subdomain assumes it.
last_verified: 2026-12-12
---

# Recon Methodology

> **In short:** Reconnaissance is split into **passive** collection, which never touches the target, and **active** collection, which does. A recon phase is run as a cycle — plan what's needed, collect it from the cheapest and quietest source first, process it into a target picture, then feed that picture to every later phase — rather than as a pile of scan output nobody reads.

MITRE ATT&CK frames the whole tactic this way: "Reconnaissance consists of techniques that involve adversaries actively or passively gathering information that can be used to support targeting."[^ta0043] On an authorized engagement the same split organizes the work and, just as importantly, organizes *risk*: passive collection carries almost none, active collection can trip a client's detections, degrade a production service, or step outside scope, so it is sequenced, logged, and gated accordingly.

## Passive vs. active

**Active scanning** reaches out and touches infrastructure the target controls. ATT&CK's definition is exact: "Active scans are those where the adversary probes victim infrastructure via network traffic, as opposed to other forms of reconnaissance that do not involve direct interaction."[^t1595] Port scans, vulnerability scans, and DNS queries sent straight to the target's own name servers are all active in this sense — they generate a packet the target's systems can log.

**Passive collection** gathers information the target has already exposed, through a third party, without any interaction with target-controlled infrastructure. OWASP's Web Security Testing Guide draws the same line for search-engine reconnaissance specifically: "direct methods relate to searching the indexes and the associated content from caches, while indirect methods relate to learning sensitive design and configuration information by searching forums, newsgroups, and tendering websites."[^wstg-info1] Either way, nothing is sent to the target. Passive DNS repositories, WHOIS archives, code-search, social media, and cached search-engine results all live here: see [OSINT](osint.md) and [DNS and domain recon](dns_and_domain_recon.md) for the sources.

The two feed each other. Passive collection narrows what active scanning needs to touch — a WHOIS record or a passive-DNS hit turns a blind sweep into a short, targeted list — and active results (an open port, a banner) in turn point back to more passive lookups (a CVE search, a vendor's own documentation). ATT&CK notes this explicitly for scanning IP blocks: "Information from these scans may reveal opportunities for other forms of reconnaissance."[^t1595-001]

## The intelligence cycle for an engagement

Recon on an authorized engagement runs as a short, repeating cycle rather than a single pass:

1. **Plan.** Start from the scope file, not curiosity: which targets are named, which methods are allowed, what's off limits ([work within scope](../../../skills/offensive_security/methodology/work_within_scope/SKILL.md)). Decide what the next phase (initial access, exploitation, social engineering) actually needs to know before spending any active-scan budget on it.
2. **Collect.** Passive first, always — it's free and invisible. Move to active only for what passive collection couldn't answer, and only against what's in scope.
3. **Process.** Turn raw hits (a DNS record, an open port, a banner, a public repo result) into a target picture: which hosts exist, what's listening, what's running, what versions, what identity and organization details a social-engineering thread could use.
4. **Disseminate.** Hand the picture to the phase that needs it — scope narrowing for exploitation, pretext material for social engineering, infrastructure choices for initial access — and keep it current as the engagement runs, since what was true on day one may not be true on day ten.

[Attack surface mapping](attack_surface_mapping.md) is where this cycle's output gets assembled into one target picture for the rest of the engagement.

## Why this split matters operationally

- **Logging and deconfliction.** Active recon is attributable: a client's SOC can see it, and an engagement's deconfliction contact needs to know it's coming. Passive recon generates nothing to deconflict.
- **Scope discipline.** Active techniques act *on* a target; passive techniques act on records *about* a target that a third party holds. A domain found in passive DNS that isn't in the scope file is a lead for the client, not a target to scan — the scope file governs action, not curiosity.
- **Sequencing cost against yield.** A vulnerability scan is also active reconnaissance in ATT&CK's model — "These scans may also include more broad attempts to Gather Victim Host Information."[^t1595-002] — and it's the noisiest, most detectable step in the whole recon phase, so it's run last, against the narrowest list passive collection and lighter active steps ([network scanning](network_scanning.md), [service enumeration](service_enumeration.md)) could produce.

## References

[^ta0043]: MITRE ATT&CK, *Reconnaissance, Tactic TA0043*, Enterprise Matrix. https://attack.mitre.org/tactics/TA0043/ (accessed 2026-12-12).
[^t1595]: MITRE ATT&CK, *Active Scanning, Technique T1595*, Enterprise Matrix. https://attack.mitre.org/techniques/T1595/ (accessed 2026-12-12).
[^t1595-001]: MITRE ATT&CK, *Active Scanning: Scanning IP Blocks, Sub-technique T1595.001*, Enterprise Matrix. https://attack.mitre.org/techniques/T1595/001/ (accessed 2026-12-12).
[^t1595-002]: MITRE ATT&CK, *Active Scanning: Vulnerability Scanning, Sub-technique T1595.002*, Enterprise Matrix. https://attack.mitre.org/techniques/T1595/002/ (accessed 2026-12-12).
[^wstg-info1]: OWASP WSTG Team, *WSTG-INFO-01: Conduct Search Engine Discovery Reconnaissance for Information Leakage*, OWASP Web Security Testing Guide v4.2. https://wstg.owasp.org/v4.2/4-Web_Application_Security_Testing/01-Information_Gathering/01-Conduct_Search_Engine_Discovery_Reconnaissance_for_Information_Leakage/ (accessed 2026-12-12).
