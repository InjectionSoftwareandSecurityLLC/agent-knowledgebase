---
title: OSINT
summary: Open-source intelligence gathering for technology-focused recon — what MITRE ATT&CK's reconnaissance techniques say to collect about hosts, networks, and organizations, and where it lives online.
sensitivity: public
skills:
  - ../../../skills/offensive_security/recon/run_osint/SKILL.md
external:
  - path: ../social_engineering/osint_for_social_engineering.md
    by: author
    summary: >
      The people-facing half of OSINT — identity and organizational intelligence
      for building a pretext. This article covers the technology-facing half:
      hosts, networks, and infrastructure.
last_verified: 2026-12-12
---

# OSINT

> **In short:** Open-source intelligence (OSINT) is everything about a target that can be learned without touching the target's own infrastructure — host details, network information, and what's exposed in search engines, code repositories, and public technical databases. It's always the first step of a recon phase, because it costs nothing, risks nothing, and narrows every active step that follows.

MITRE ATT&CK groups reconnaissance by *what* is gathered rather than *how*. The two technology-facing categories are victim host information and victim network information; a third, searching open websites and technical databases, names where both are commonly found without any interaction with the victim at all.

## Victim host information

ATT&CK's Gather Victim Host Information technique covers administrative and configuration detail about individual systems: "Information about hosts may include a variety of details, including administrative data (ex: name, assigned IP, functionality, etc.) as well as specifics regarding its configuration (ex: operating system, language, etc.)."[^t1592] Much of this is exposed passively — "Information about hosts may also be exposed to adversaries via online or other accessible data sets (ex: Social Media or Search Victim-Owned Websites)"[^t1592] — and some leaks through ordinary web traffic: "Adversaries may also gather victim host information via User-Agent HTTP headers, which are sent to a server to identify the application, operating system, vendor, and/or version of the requesting user agent."[^t1592]

## Victim network information

The companion technique, Gather Victim Network Information, covers the organization's network as a whole: "Information about networks may include a variety of details, including administrative data (ex: IP ranges, domain names, etc.) as well as specifics regarding its topology and operations."[^t1590] Two sub-techniques matter most for a technology-focused recon phase and get their own article, [DNS and domain recon](dns_and_domain_recon.md): DNS records, and the IP address ranges a target owns, which "may also enable an adversary to derive other details about a victim, such as organizational size, physical location(s), Internet service provider, and where/how their publicly-facing infrastructure is hosted."[^t1590-005]

## Where it's found without touching the target

ATT&CK's Search Open Technical Databases technique names the public record sources: "Information about victims may be available in online databases and repositories, such as registrations of domains/certificates as well as public collections of network data/artifacts gathered from traffic and/or scans."[^t1596] Two sub-techniques are the backbone of passive infrastructure recon:

- **WHOIS.** "WHOIS data is stored by regional Internet registries (RIR) responsible for allocating and assigning Internet resources such as domain names. Anyone can query WHOIS servers for information about a registered domain, such as assigned IP blocks, contact information, and DNS nameservers."[^t1596-002]
- **Passive DNS.** "Threat actors can query nameservers for a target organization directly, or search through centralized repositories of logged DNS query responses (known as passive DNS)."[^t1596-001] Querying the target's own nameservers directly is active; reading a third-party passive-DNS repository's logged history of those answers is not.

The companion technique, Search Open Websites/Domains, names the same idea for general web content: "Information about victims may be available in various online sites, such as social media, news sites, or those hosting information about business operations such as hiring or requested/rewarded contracts."[^t1593] Its search-engines sub-technique is the most generally useful for a technology recon phase — "Search engine services typically crawl online sites to index content and may provide users with specialized syntax to search for specific keywords or specific types of content (i.e. filetypes)."[^t1593-002] — and OWASP's testing guide gives the practical version: search more than one engine, because "different search engines may generate different results," and lists purpose-built options including Shodan, "a service for searching Internet-connected devices and services," alongside the general-purpose engines.[^wstg-info1] The guide's advanced-syntax list is a direct toolkit for this: `site:` to limit a search to a domain, `inurl:` and `intitle:` to search a URL or page title, and `intext:`/`inbody:` to search page content.[^wstg-info1]

A target's own websites are a separate, narrower source: "Adversaries may search websites owned by the victim for information that can be used during targeting. Victim-owned websites may contain a variety of details, including names of departments/divisions, physical locations, and data about key employees such as names, roles, and contact info."[^t1594] This overlaps with [web app recon](web_app_recon.md)'s page-content review, but reading a site the normal way (not probing it) is still passive collection.

## What this feeds

A technology OSINT pass produces exactly the narrowed target list [recon methodology](recon_methodology.md)'s intelligence cycle calls for: domains and IP ranges to confirm are in scope, hostnames to resolve, and technology hints (a job posting naming a stack, a code repo naming an internal tool) worth checking before a single active probe is sent. Identity and organizational detail about people, rather than infrastructure, belongs to [OSINT for Social Engineering](../social_engineering/osint_for_social_engineering.md) instead.

## References

[^t1592]: MITRE ATT&CK, *Gather Victim Host Information, Technique T1592*, Enterprise Matrix. https://attack.mitre.org/techniques/T1592/ (accessed 2026-12-12).
[^t1590]: MITRE ATT&CK, *Gather Victim Network Information, Technique T1590*, Enterprise Matrix. https://attack.mitre.org/techniques/T1590/ (accessed 2026-12-12).
[^t1590-005]: MITRE ATT&CK, *Gather Victim Network Information: IP Addresses, Sub-technique T1590.005*, Enterprise Matrix. https://attack.mitre.org/techniques/T1590/005/ (accessed 2026-12-12).
[^t1596]: MITRE ATT&CK, *Search Open Technical Databases, Technique T1596*, Enterprise Matrix. https://attack.mitre.org/techniques/T1596/ (accessed 2026-12-12).
[^t1596-002]: MITRE ATT&CK, *Search Open Technical Databases: WHOIS, Sub-technique T1596.002*, Enterprise Matrix. https://attack.mitre.org/techniques/T1596/002/ (accessed 2026-12-12).
[^t1596-001]: MITRE ATT&CK, *Search Open Technical Databases: DNS/Passive DNS, Sub-technique T1596.001*, Enterprise Matrix. https://attack.mitre.org/techniques/T1596/001/ (accessed 2026-12-12).
[^t1593]: MITRE ATT&CK, *Search Open Websites/Domains, Technique T1593*, Enterprise Matrix. https://attack.mitre.org/techniques/T1593/ (accessed 2026-12-12).
[^t1593-002]: MITRE ATT&CK, *Search Open Websites/Domains: Search Engines, Sub-technique T1593.002*, Enterprise Matrix. https://attack.mitre.org/techniques/T1593/002/ (accessed 2026-12-12).
[^t1594]: MITRE ATT&CK, *Search Victim-Owned Websites, Technique T1594*, Enterprise Matrix. https://attack.mitre.org/techniques/T1594/ (accessed 2026-12-12).
[^wstg-info1]: OWASP WSTG Team, *WSTG-INFO-01: Conduct Search Engine Discovery Reconnaissance for Information Leakage*, OWASP Web Security Testing Guide v4.2. https://wstg.owasp.org/v4.2/4-Web_Application_Security_Testing/01-Information_Gathering/01-Conduct_Search_Engine_Discovery_Reconnaissance_for_Information_Leakage/ (accessed 2026-12-12).
