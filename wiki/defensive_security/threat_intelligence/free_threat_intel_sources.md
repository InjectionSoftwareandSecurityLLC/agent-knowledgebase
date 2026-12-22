---
title: Free Threat Intelligence Sources and Platforms
summary: "A practical comparison of free advisories, catalogs, blocklists and community IOC feeds (CISA KEV, Spamhaus DROP, GreyNoise Community, abuse.ch URLhaus/ThreatFox/MalwareBazaar, AlienVault OTX), their licensing and commercial limits as of December 2026, and when MISP or OpenCTI is worth running."
sensitivity: public
skills:
  - ../../../skills/defensive_security/threat_intelligence/use_threat_intelligence/SKILL.md
external: []
last_verified: 2026-12-21
---

# Free Threat Intelligence Sources and Platforms

> **In short:** Start with two zero-cost, low-noise sources—CISA's KEV catalog and advisories for patching, and Spamhaus DROP for perimeter blocking—plus GreyNoise Community for alert triage. Read terms of use carefully before wiring community feeds into a commercial product: abuse.ch feeds require an Auth-Key and limit free bulk use to non-profit purposes, while Feodo Tracker's datasets are currently empty following Operation Endgame.

More feeds do not mean better security. Every feed you ingest adds false positives to investigate, credentials to rotate and license terms to check. Choose sources based on four criteria: **signal-to-noise ratio**, **terms of use** (non-profit vs commercial), **data confidentiality** (downloading a list locally vs sending internal indicators to a third-party lookup API), and **operational effort**.

## Categories of free sources

1. **Vulnerability and campaign advisories:** Official notices telling you what is actively exploited so you can patch or mitigate. Highest signal per minute spent.
2. **Curated perimeter blocklists:** Small, high-confidence IP/CIDR lists safe to enforce at a firewall or edge router.
3. **Contextual enrichment APIs:** Lookups you run *only when an alert fires*, to answer whether an IP is an internet-wide scanner or a targeted probe.
4. **Community IOC and malware exchanges:** Large, fast-moving repositories of malicious URLs, hashes and C2 indicators. Useful for enrichment and research, noisy if fed blindly into automated blocks.
5. **Threat intelligence platforms (TIPs):** Self-hosted databases (MISP, OpenCTI) that aggregate, correlate and redistribute STIX/TAXII feeds.

## Comparison of sources and platforms (as of 2026-12)

| Source / Tool | What it is | License / Terms of use | Maintainer | Maturity as of 2026-12 |
|---|---|---|---|---|
| [CISA KEV Catalog](https://www.cisa.gov/known-exploited-vulnerabilities-catalog) | Authoritative catalog of CVEs with active exploitation in the wild; JSON and CSV feeds | Public domain / no-cost public access; JSON schema updated 2026-09-02[^kev] | CISA | Active, continuously updated[^kev] |
| [CISA Advisories](https://www.cisa.gov/news-events/cybersecurity-advisories) | Alerts, ICS advisories and detailed Cybersecurity Advisories with TTPs and mitigations | Public domain / RSS and web feeds[^cisa-adv] | CISA | Active, continuously updated[^cisa-adv] |
| [Spamhaus DROP](https://www.spamhaus.org/blocklists/do-not-route-or-peer/) | Advisory CIDR blocklist of severely malicious networks (eDROP merged into DROP on 2024-04-10)[^drop] | Free of charge for DROP under fair use; commercial RPZ/DQS tiers paid[^drop] | Spamhaus | Active, production standard[^drop] |
| [GreyNoise Community API](https://docs.greynoise.io/docs/community) | IP lookup distinguishing benign services (RIOT) from mass internet scanners (Noise)[^gn] | Free community tier with account/API key and rate limits; paid tiers for bulk/Enterprise[^gn] | GreyNoise | Active; `pygreynoise` MIT SDK pushed 2026-12-12[^gn-gh] |
| [abuse.ch URLhaus](https://urlhaus.abuse.ch/) | Community database and API of malware distribution URLs (CSV, RPZ, Suricata)[^urlhaus-api] | Free Auth-Key required; free under fair use for not-for-profit use; commercial use may need a Spamhaus plan; AI training disallowed without consent[^abuse-tos] | abuse.ch AG / Spamhaus | Active, daily updates[^abuse-home] |
| [abuse.ch ThreatFox](https://threatfox.abuse.ch/) | Community IOC database (IPs, domains, hashes) linked to malware families[^tfox] | Same Auth-Key, non-profit fair use and Spamhaus commercial terms as URLhaus[^abuse-tos] | abuse.ch AG / Spamhaus | Active[^abuse-home] |
| [abuse.ch MalwareBazaar](https://bazaar.abuse.ch/) | Malware sample exchange and hash lookup API[^bazaar] | Same Auth-Key, non-profit fair use and Spamhaus commercial terms as URLhaus[^abuse-tos] | abuse.ch AG / Spamhaus | Active[^abuse-home] |
| [abuse.ch Feodo Tracker](https://feodotracker.abuse.ch/) | Botnet C2 tracker (Dridex, Emotet, TrickBot, QakBot, BazarLoader)[^feodo] | CC0 for commercial and non-commercial use[^abuse-tos] | abuse.ch AG | Datasets currently empty since Operation Endgame[^abuse-home][^feodo] |
| [AlienVault OTX](https://otx.alienvault.com/) | Crowdsourced threat pulse sharing and indicator lookup (now under LevelBlue)[^otx-sdk] | Free account / API key; check current LevelBlue portal terms | LevelBlue (formerly AT&T / AlienVault) | Web portal is JS-rendered; `OTX-Python-SDK` last pushed 2024-05-09 (not archived)[^otx-sdk] |
| [MISP](https://www.misp-project.org/) | Self-hosted threat intelligence and sharing platform with galaxies, taxonomies and TAXII 2.1[^misp] | AGPL-3.0[^misp-gh] | MISP Project / CIRCL | Active; v3.0.1 released 2026-12-18 (6,814 stars)[^misp-gh] |
| [OpenCTI](https://docs.opencti.io/latest/) | STIX 2.1 knowledge-graph threat intelligence platform and connectors[^opencti] | Apache-2.0 (Community Edition)[^opencti-gh] | Filigran | Active; v7.261215.0 released 2026-12-15 (10,662 stars)[^opencti-gh] |

## Important operational caveats (2026)

- **abuse.ch authentication and commercial terms:** Under the Terms of Use (effective November 2025, updated 21 October 2026), accessing the abuse.ch platforms requires authenticating via `auth.abuse.ch` for an Auth-Key.[^abuse-tos][^urlhaus-api] Free access under Fair Use Principles is scoped to "not-for-profit purposes", while companies or individuals with "commercial or for- profit needs may require a paid subscription" managed by Spamhaus unless they qualify under the six-month contributor policy.[^abuse-tos] Those terms also prohibit using platform data to train or customize AI models without Spamhaus's prior written consent.[^abuse-tos]
- **Feodo Tracker is empty:** Old blog posts and firewall scripts still pull Feodo Tracker blocklists expecting botnet C2 IPs. As abuse.ch states directly on its homepage, "since Operation Endgame, this dataset is empty".[^abuse-home] Do not treat an empty Feodo list as a broken script, and do not rely on it as an active control.
- **Spamhaus DROP absorbed eDROP:** On 10 April 2024, "eDROP data was combined into the DROP list", so pulling DROP alone gives both lists.[^drop]
- **Confidentiality of lookups:** Downloading a local copy of CISA KEV or Spamhaus DROP reveals nothing about your alerts. Querying an external API with an internal URL, customer email domain or suspicious sample hash discloses that you observed it—redact or keep queries to public infrastructure indicators only.

## How to choose without overbuilding

- **Solo builder or small SaaS (1–5 engineers):** Skip MISP and OpenCTI. Consume CISA KEV and vendor advisories in your vulnerability tracker, apply Spamhaus DROP at your edge or firewall, and keep a short script (or manual bookmark) for GreyNoise Community lookups during incident triage.
- **Growing security team with multiple feeds or partners:** Deploy MISP if your primary need is sharing indicator events, taxonomies and STIX/TAXII feeds with peer CERTs or sector partners. Deploy OpenCTI if you want a STIX 2.1 relationship graph connecting threat actors, campaigns, reports and observables across connectors. Both require dedicated hosting, backups, connector tuning and ongoing maintenance.

The short Python snippet below illustrates a zero-platform pattern: filtering a local IOC list so expired indicators drop out automatically before any firewall or DNS rule is generated.

<!-- check: run -->
```python
from datetime import date

INDICATORS = [
    {"value": "198.51.100.42", "source": "spamhaus_drop", "expires": "2027-01-15"},
    {"value": "203.0.113.99", "source": "incident_2026_11", "expires": "2026-12-01"},
]


def active_blocks(rows, today):
    return [
        r for r in rows
        if date.fromisoformat(r["expires"]) >= today
    ]


for row in active_blocks(INDICATORS, date(2026, 12, 21)):
    print(row["value"], row["source"], row["expires"])
```

Output:

<!-- check: output -->
```
198.51.100.42 spamhaus_drop 2027-01-15
```

## Further reading

- [Threat Intelligence Basics](threat_intelligence_basics.md): TLP 2.0 markings, the Pyramid of Pain and STIX/TAXII.
- [Lookalike Domains and Brand Impersonation](lookalike_domains.md): monitoring external domain and certificate abuse.

## References

[^kev]: CISA, *Known Exploited Vulnerabilities Catalog*. https://www.cisa.gov/known-exploited-vulnerabilities-catalog (accessed 2026-12-21).
[^cisa-adv]: CISA, *Cybersecurity Alerts & Advisories*. https://www.cisa.gov/news-events/cybersecurity-advisories (accessed 2026-12-21).
[^drop]: Spamhaus, *Don't Route Or Peer Lists (DROP)*. https://www.spamhaus.org/blocklists/do-not-route-or-peer/ (accessed 2026-12-21).
[^gn]: GreyNoise, *Community API Documentation*. https://docs.greynoise.io/docs/community (accessed 2026-12-21).
[^gn-gh]: GreyNoise Intelligence, *pygreynoise* repository. https://github.com/GreyNoise-Intelligence/pygreynoise (accessed 2026-12-21).
[^urlhaus-api]: abuse.ch, *URLhaus Community API*. https://urlhaus.abuse.ch/api/ (accessed 2026-12-21).
[^abuse-tos]: abuse.ch AG, *Terms of Use - abuse.ch Platforms* (updated 21 October 2026). https://abuse.ch/terms-of-use/ (accessed 2026-12-21).
[^abuse-home]: abuse.ch, *abuse.ch Homepage*. https://abuse.ch/ (accessed 2026-12-21).
[^tfox]: abuse.ch, *ThreatFox*. https://threatfox.abuse.ch/ (accessed 2026-12-21).
[^bazaar]: abuse.ch, *MalwareBazaar*. https://bazaar.abuse.ch/ (accessed 2026-12-21).
[^feodo]: abuse.ch, *Feodo Tracker*. https://feodotracker.abuse.ch/ (accessed 2026-12-21).
[^otx-sdk]: AlienVault OTX, *OTX-Python-SDK* repository. https://github.com/AlienVault-OTX/OTX-Python-SDK (accessed 2026-12-21).
[^misp]: MISP Project, *MISP Open Source Threat Intelligence Platform*. https://www.misp-project.org/ (accessed 2026-12-21).
[^misp-gh]: MISP Project, *MISP* GitHub repository (`v3.0.1`, 2026-12-18). https://github.com/MISP/MISP (accessed 2026-12-21).
[^opencti]: Filigran, *OpenCTI Documentation*. https://docs.opencti.io/latest/ (accessed 2026-12-21).
[^opencti-gh]: Filigran, *OpenCTI* GitHub repository (`7.261215.0`, 2026-12-15). https://github.com/OpenCTI-Platform/opencti (accessed 2026-12-21).
