---
name: use_threat_intelligence
description: >
  Use external threat intelligence on a small team without running a full TI
  program: tie feeds to your asset inventory, pick free advisories and
  community feeds, respect TLP 2.0 and feed terms of use, and turn signals
  into patches, expiring blocks or behavioural detections. Use when setting up
  feeds, triaging advisories or handling shared indicators.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/threat_intelligence/threat_intelligence_basics.md
  - ../../../../wiki/defensive_security/threat_intelligence/free_threat_intel_sources.md
external: []
---

# Use Threat Intelligence

**Use this when:** a small team needs actionable warnings about what attacks its stack without drowning in raw indicator feeds.

## Rules
- Tie every feed and advisory subscription to your asset inventory; drop sources that describe software or regions you do not operate.
- Patch and isolate first on CISA KEV and vendor advisories for software you run ([manage_vulnerabilities](../../vulnerability_management/manage_vulnerabilities/SKILL.md)).
- Treat raw IP, URL and hash indicators as short-lived: give every firewall or DNS block an expiry date and a source tag so stale entries age out.
- Never upload private logs, internal IPs, or proprietary samples to a public community platform without checking confidentiality and sharing policy.
- Follow FIRST Traffic Light Protocol 2.0 labels strictly: `TLP:RED` stays with the named recipient; `TLP:AMBER` stays within your organization and its clients (`TLP:AMBER+STRICT` organization only); `TLP:GREEN` stays within the defender community and never goes to public channels; `TLP:CLEAR` is unrestricted.
- Check feed licenses before commercial use: abuse.ch URLhaus, ThreatFox and MalwareBazaar are free for non-profit use with an Auth-Key under fair use, whereas commercial use may require a Spamhaus subscription and AI training on their data is disallowed without consent.
- Do not deploy MISP or OpenCTI until feed volume, partner sharing or graph correlation justifies operating another stateful service.

## Steps
1. List what you run (OS, cloud, containers, web frameworks, mail, VPN, critical vendors) as your intelligence requirements.
2. Subscribe to CISA Cybersecurity Advisories, the CISA KEV catalog (JSON/CSV), and security announcements for each vendor in step 1.
3. Add at most two automated block/enrichment feeds suited to a small footprint: Spamhaus DROP for perimeter IP filtering and GreyNoise Community API (`https://api.greynoise.io/v3/community/{ip}`) to separate internet-wide background noise from targeted traffic during triage.
4. For malware URL/IOC triage (non-profit, or licensed commercially via Spamhaus), register an abuse.ch Auth-Key and query URLhaus, ThreatFox or MalwareBazaar only for alerts under investigation. Do not rely on Feodo Tracker: its datasets are empty following Operation Endgame.
5. Route each signal to the right action: KEV/advisory hit -> patch workflow; high-confidence network IOC -> time-bounded blocklist; attacker TTP -> behavioural Sigma rule ([write_detections](../../detection_and_monitoring/write_detections/SKILL.md)).
6. Review active indicator blocks monthly and purge expired entries or noisy feeds.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Exploited CVEs and advisories | CISA KEV + Advisories | Vendor security feeds, NVD | Free, public domain; JSON/CSV/RSS |
| Perimeter bad-network blocklist | Spamhaus DROP | — (eDROP merged into DROP in 2024) | Free under fair use; commercial RPZ/DQS tiers paid |
| Scanner vs targeted triage | GreyNoise Community API | AlienVault OTX (LevelBlue) | GreyNoise free tier rate-limited, needs account; OTX SDK older (last push 2024-05) |
| Malware URL and IOC lookup | abuse.ch URLhaus / ThreatFox | MalwareBazaar | Needs free Auth-Key; free non-profit, commercial may need Spamhaus plan |
| Threat intel platform (high volume) | None (scripts + git) | MISP (AGPL-3.0), OpenCTI (Apache-2.0) | Only when sharing via STIX 2.1 / TAXII 2.1 or multi-feed correlation |

## Decisions
- If an indicator comes marked `TLP:RED` or `TLP:AMBER+STRICT` → keep it out of public repos, public tickets and external enrichment APIs.
- If a feed produces false-positive blocks on legitimate partners or CDNs → expire the indicator and switch to enrichment-only rather than inline blocking.
- If an indicator lacks context on *how* the actor operates → check ATT&CK techniques and write a behavioural detection instead of chasing rotating hashes.
- If unsure → grill the maintainer.
