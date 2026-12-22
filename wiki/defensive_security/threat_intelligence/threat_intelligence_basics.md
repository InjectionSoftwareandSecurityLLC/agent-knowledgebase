---
title: Threat Intelligence Basics for a Small Team
summary: "What threat intelligence means in practice without a dedicated TI team: tying requirements to your asset inventory, the intelligence lifecycle and levels, TLP 2.0 sharing rules, STIX 2.1 and TAXII 2.1, and prioritizing behaviour via the Pyramid of Pain."
sensitivity: public
skills:
  - ../../../skills/defensive_security/threat_intelligence/use_threat_intelligence/SKILL.md
external: []
last_verified: 2026-12-21
---

# Threat Intelligence Basics for a Small Team

> **In short:** Threat intelligence only pays off when it changes a decision you make—what you patch first, what you block at the perimeter, or what behaviour you alert on. Start from what you actually run, handle shared intelligence under FIRST's Traffic Light Protocol (TLP 2.0), and aim your detections at attacker behaviour rather than chasing short-lived IP addresses and file hashes.

NIST defines cyber threat information broadly: "Cyber threat information is any information that can help an organization identify, assess, monitor, and respond to cyber threats."[^800-150] That includes indicators of compromise (IOCs), tactics, techniques and procedures (TTPs), defensive mitigations, and incident findings.[^800-150] For a small team running Linux, containers, cloud services and a handful of SaaS accounts, the goal is not to build an intelligence department; it is to filter out everything unrelated to your stack and route the rest to action.

## The intelligence lifecycle, scaled down

NIST SP 800-150 recommends scoping information-sharing activities around clear goals, identifying relevant sources, enforcing distribution rules, and feeding intelligence back into overall security operations.[^800-150] In practice, that loop has five steps:

1. **Requirements (what you run).** Your [vulnerability inventory](../vulnerability_management/vulnerability_prioritization.md#know-what-you-run) defines what you care about: operating systems, cloud provider services, web frameworks, mail setup, VPN and critical SaaS vendors. Intelligence about industrial control systems or desktop software you do not deploy goes unread.
2. **Collection.** Subscribe to a small set of high-signal feeds and advisories (covered in [free threat intelligence sources](free_threat_intel_sources.md)).
3. **Processing and triage.** Deduplicate indicators, normalize timestamps, and discard entries that lack context or target software you do not run.
4. **Action.** Route each signal to the right queue: a known exploited vulnerability goes to [vulnerability prioritization](../vulnerability_management/vulnerability_prioritization.md), a high-confidence botnet or scanner range goes to an expiring blocklist, and a newly documented technique becomes a Sigma rule in [detection engineering](../detection_and_monitoring/detection_engineering.md).
5. **Feedback.** Measure whether a feed produced real blocks or alerts or only false positives, and drop noisy feeds.

## Levels of intelligence

Threat reporting is commonly grouped into four audiences, each with a different shelf life:

| Level | Answers | Audience | Example |
|---|---|---|---|
| Strategic | What risks and trends affect our business or sector? | Leadership, risk owners | Annual threat landscape reports, regulatory advisories |
| Operational | Which campaigns or threat actors target stacks like ours, and how? | Incident responders, security leads | CISA Cybersecurity Advisories detailing active campaigns |
| Tactical | What TTPs do attackers use during an intrusion? | Detection engineers, defenders | ATT&CK technique mappings and behaviour patterns |
| Technical | Which specific hashes, IPs, domains or URLs are malicious right now? | Firewalls, DNS resolvers, SIEMs | CISA KEV CVE IDs, Spamhaus DROP prefixes, URLhaus URLs |

Small teams get the highest return from two opposite ends: **tactical** reporting that improves long-lived detections, and curated **technical** signals such as CISA's Known Exploited Vulnerabilities (KEV) catalog.

## The Pyramid of Pain

David Bianco's Pyramid of Pain ranks indicator types by how much it costs an adversary when you detect and deny them.[^pyramid] Hash values, IP addresses and domain names sit at the bottom: changing a single byte produces a brand-new file hash, and attackers rotate cloud IPs with minimal effort.[^pyramid] At the apex sit Tactics, Techniques and Procedures (TTPs), where "you are operating directly on adversary behaviors, not against their tools", forcing the attacker to change how they operate rather than swapping infrastructure.[^pyramid]

For how to write behavioural detections in Sigma and map them to MITRE ATT&CK, see [detection engineering](../detection_and_monitoring/detection_engineering.md#aim-high-on-the-pyramid-of-pain). When you do ingest raw technical IOCs—IPs, URLs or domains—give every block an expiry date so yesterday's compromised VPS does not stay blocked after a legitimate customer inherits it.

## Sharing markings: TLP 2.0

When you receive advisories from peers, ISACs, vendors or incident partners, handle them according to FIRST's Traffic Light Protocol (TLP) version 2.0. The standard defines four labels—written in capitals with no spaces, and kept untranslated even in non-English text:[^tlp]

- **`TLP:RED`**: "TLP:RED = For the eyes and ears of individual recipients only, no further disclosure." Used when sharing further would create significant risk to privacy, reputation or operations.[^tlp]
- **`TLP:AMBER`**: "TLP:AMBER = Limited disclosure, recipients can only spread this on a need-to-know basis within their organization and its clients. Note that TLP:AMBER+STRICT restricts sharing to the organization only."[^tlp]
- **`TLP:GREEN`**: "TLP:GREEN = Limited disclosure, recipients can spread this within their community." May go to peer defenders and partner organizations, never to publicly accessible channels.[^tlp]
- **`TLP:CLEAR`**: "TLP:CLEAR = Recipients can spread this to the world, there is no limit on disclosure."[^tlp]

For a small team using AI tools or external enrichment APIs, TLP creates a concrete operational rule: never paste `TLP:RED` or `TLP:AMBER+STRICT` incident details into a public lookup tool, public issue tracker or third-party model endpoint that retains prompts.

<!-- check: run -->
```python
def may_share(tlp_label, destination):
    """Enforce FIRST TLP 2.0 boundaries before exporting an indicator or note."""
    rules = {
        "TLP:RED": set(),
        "TLP:AMBER+STRICT": {"internal_need_to_know"},
        "TLP:AMBER": {"internal_need_to_know", "affected_clients"},
        "TLP:GREEN": {"internal_need_to_know", "affected_clients", "defender_community"},
        "TLP:CLEAR": {"internal_need_to_know", "affected_clients", "defender_community", "public"},
    }
    allowed = rules.get(tlp_label.strip().upper(), set())
    return destination in allowed


for label, dest in [
    ("TLP:RED", "internal_need_to_know"),
    ("TLP:AMBER+STRICT", "affected_clients"),
    ("TLP:AMBER", "affected_clients"),
    ("TLP:GREEN", "public"),
    ("TLP:CLEAR", "public"),
]:
    print(f"{label} -> {dest}: {'allow' if may_share(label, dest) else 'block'}")
```

Output:

<!-- check: output -->
```
TLP:RED -> internal_need_to_know: block
TLP:AMBER+STRICT -> affected_clients: block
TLP:AMBER -> affected_clients: allow
TLP:GREEN -> public: block
TLP:CLEAR -> public: allow
```

## Formats and transport: STIX 2.1 and TAXII 2.1

When threat feeds move beyond plain CSV/JSON lists, two OASIS standards dominate:

- **STIX 2.1** (Structured Threat Information Expression) is a JSON-based language and serialization format representing objects—such as Threat Actors, Malware, Campaigns, Indicators and Courses of Action—and the relationships between them.[^stix]
- **TAXII 2.1** (Trusted Automated Exchange of Intelligence Information) "is an application protocol for exchanging CTI over HTTPS" using RESTful endpoints called Collections (request-response repositories) grouped under API Roots.[^taxii]

As OASIS notes, "STIX and TAXII are independent standards: the structures and serializations of STIX do not rely on any specific transport mechanism, and TAXII can be used to transport non-STIX data."[^taxii] You do not need to deploy a STIX/TAXII server to consume CISA KEV or Spamhaus DROP; you only encounter STIX and TAXII when integrating with commercial threat feeds, ISACs or a threat intelligence platform such as MISP or OpenCTI.

## Further reading

- [Free Threat Intelligence Sources](free_threat_intel_sources.md): concrete free feeds, licensing terms and when to avoid running a platform.
- [Detection Engineering for a Small Team](../detection_and_monitoring/detection_engineering.md): turning TTPs into Sigma rules.
- [Vulnerability Prioritization](../vulnerability_management/vulnerability_prioritization.md): acting on CISA KEV and EPSS.

## References

[^800-150]: Chris Johnson, Lee Badger, David Waltermire, Julie Snyder and Clem Skorupka, *SP 800-150: Guide to Cyber Threat Information Sharing*, NIST, October 2016. https://csrc.nist.gov/pubs/sp/800/150/final (accessed 2026-12-21).
[^pyramid]: David J. Bianco, *The Pyramid of Pain*, Enterprise Detection & Response, March 2013 (updated January 2014). https://detect-respond.blogspot.com/2013/03/the-pyramid-of-pain.html (accessed 2026-12-21).
[^tlp]: FIRST, *Traffic Light Protocol (TLP) — TLP Standards Definitions and Usage Guidance Version 2.0*. https://www.first.org/tlp/ (accessed 2026-12-21).
[^stix]: OASIS Cyber Threat Intelligence TC, *Introduction to STIX*. https://oasis-open.github.io/cti-documentation/stix/intro (accessed 2026-12-21).
[^taxii]: OASIS Cyber Threat Intelligence TC, *Introduction to TAXII*. https://oasis-open.github.io/cti-documentation/taxii/intro (accessed 2026-12-21).
