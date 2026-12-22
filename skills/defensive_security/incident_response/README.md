---
sensitivity: public
---

# Incident Response

Procedures for handling a security incident. The explanations are in [wiki/defensive_security/incident_response](../../../wiki/defensive_security/incident_response/README.md). For plain outages, see [run_incident](../../engineering/infrastructure/run_incident/SKILL.md).

| Skill | Use when |
|---|---|
| [respond_to_security_incident](respond_to_security_incident/SKILL.md) | A compromise or data exposure is suspected and you need the first hours' order of work |
| [triage_compromised_host](triage_compromised_host/SKILL.md) | A Linux server or container host may be attacker-controlled and evidence must be kept |
| [respond_to_account_compromise](respond_to_account_compromise/SKILL.md) | A cloud, GitHub, email or SaaS account, or an API key, may be in someone else's hands |
| [notify_breach](notify_breach/SKILL.md) | An incident may have exposed personal or customer data and notice duties may apply |
| [collect_forensic_evidence](collect_forensic_evidence/SKILL.md) | Preserving volatile state, memory, disk snapshots, and cloud/SaaS audit logs without tipping off an attacker |
| [analyze_memory](analyze_memory/SKILL.md) | Capturing and triaging volatile memory with AVML, WinPmem, Volatility 3, or MemProcFS |
| [build_forensic_timeline](build_forensic_timeline/SKILL.md) | Merging host, event-log, and cloud records into one UTC timeline with Hayabusa, Chainsaw, Eric Zimmerman tools, or Plaso and Timesketch |
| [analyze_phishing_email](analyze_phishing_email/SKILL.md) | Triaging suspicious `.eml` headers, URLs, and attachments without detonating links or leaking sensitive content |
| [triage_suspicious_file](triage_suspicious_file/SKILL.md) | Isolating and statically triaging suspicious binaries or scripts with DIE, FLOSS, capa, YARA-X, CyberChef, and private sandboxes |
| [run_tabletop_exercise](run_tabletop_exercise/SKILL.md) | Preparing, facilitating, and tracking After-Action Reports for a 60–90 minute incident tabletop exercise |
