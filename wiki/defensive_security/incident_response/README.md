---
sensitivity: public
---

# Incident Response

How to respond when a system or account is compromised: the lifecycle that NIST and CISA describe and a small-team version of it, how to collect evidence without destroying it, and what the law and contracts require you to tell people. The matching how-to skills are in [skills/defensive_security/incident_response](../../../skills/defensive_security/incident_response/README.md). Outage handling is in [engineering/infrastructure](../../engineering/infrastructure/incident_response.md).

| Article | What it explains |
|---|---|
| [The Security Incident Response Lifecycle](incident_response_lifecycle.md) | NIST SP 800-61 Rev. 3 and CISA's playbook, containment, scoping, eradication, compromised accounts and keys, and when to call outside help |
| [Digital Forensics Basics for a Compromised Server](digital_forensics_basics.md) | The order of volatility, chain of custody, snapshots, a read-only Linux live-response routine and container evidence |
| [Breach Notification](breach_notification.md) | What counts as a breach, who must be told and when, GDPR Articles 33 and 34, US state laws and contractual duties |
| [The DFIR Toolkit - Collection, Analysis and Case Tools](dfir_toolkit.md) | Choosing evidence collection, memory, timeline, malware triage, case tracking, and cloud/identity log tools with licenses and December 2026 maturity |
| [Memory Forensics](memory_forensics.md) | Acquiring volatile memory (AVML, LiME, WinPmem), building Linux symbol tables with `dwarf2json`, triaging with Volatility 3 and MemProcFS, and handing off |
| [Forensic Timeline Analysis](timeline_analysis.md) | Reconstructing compromises in UTC, handling clock drift, super-timelines (Plaso, Timesketch) vs. targeted triage (Hayabusa, Chainsaw, Eric Zimmerman tools) |
| [Phishing Email Analysis](phishing_analysis.md) | Reading `Received` and `Authentication-Results` headers, extracting URLs offline, sandbox privacy traps (urlscan.io, VirusTotal, PhishTool), and scoping |
| [Malware Triage for Defenders](malware_triage_for_defenders.md) | Safe isolation, static triage (DIE, FLOSS, capa, YARA-X, CyberChef), public sandbox sharing risks vs. self-hosted CAPEv2, and escalation |
| [Incident Response Tabletop Exercises](tabletop_exercises.md) | Using CISA CTEPs and NIST SP 800-84 structure for small-SaaS scenarios, timed injects, hotwashes, After-Action Reports, and Backdoors & Breaches |
