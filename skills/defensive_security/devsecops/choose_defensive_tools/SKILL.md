---
name: choose_defensive_tools
description: >
  Pick established, maintained defensive security tools across all subdomains
  without tool sprawl: free open-source defaults, self-hosted vs managed
  tradeoffs, confidentiality and telemetry checks, and when to pay for a
  commercial tier. Use when selecting tools for a blue-team or SaaS security
  stack.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/devsecops/defensive_toolbox.md
external: []
---

# Choose Defensive Tools

**Use this when:** deciding which defensive tool to adopt for a security need, auditing an existing stack for abandoned or redundant tools, or choosing between self-hosting and a managed service. Full domain-wide comparison and rationale: [the defensive toolbox](../../../../wiki/defensive_security/devsecops/defensive_toolbox.md).

## Rules
- Start with settings and built-in platform controls before adding a new agent or server ([secure_saas_baseline](../secure_saas_baseline/SKILL.md)).
- Verify maintenance before adopting any tool: check its latest release, commit activity, archived status and license. Treat newer or single-maintainer projects as *emerging*, never as a default.
- Check where data goes before connecting production assets: cloud lookups, community IP sharing, public sandbox tiers and default usage telemetry can leak internal hostnames, source code or customer data.
- One tool per job beats five overlapping dashboards nobody checks. Adopt a platform (SIEM, findings tracker, TIP) only when volume outgrows simple scripts and alerts.
- Prefer free, open-source, self-hostable defaults on Linux servers and CI; pay for commercial tools where ops overhead or endpoint prevention matters most (employee laptops, managed DDoS edge, M365/Entra ecosystems).
- Review your tool inventory annually; retire tools whose advisories, rules or releases have stalled.

## Quick Pick by Job

| Domain / Job | Free / OSS default | Realistic paid / managed path | Go to skill |
|---|---|---|---|
| CI & supply-chain gates | Gitleaks, Semgrep OSS, OSV-Scanner, Trivy, Cosign | GitHub Advanced Security | [pipeline_security_gates](../pipeline_security_gates/SKILL.md) |
| Vuln scanning & SBOMs | OSV-Scanner, Trivy, Syft, Wazuh, ZAP, Prowler | Tenable Nessus / Qualys / Rapid7 | [scan_for_vulnerabilities](../../vulnerability_management/scan_for_vulnerabilities/SKILL.md), [track_findings_and_sboms](../../vulnerability_management/track_findings_and_sboms/SKILL.md) |
| Patching & updates | `unattended-upgrades`/`dnf-automatic`, Dependabot, Renovate | Ubuntu Pro Livepatch, Windows Autopatch | [patch_systems](../../vulnerability_management/patch_systems/SKILL.md) |
| SIEM & log shipping | Wazuh or Grafana Loki + Vector (Security Onion for NSM) | Microsoft Sentinel, Datadog, Panther | [build_detection_stack](../../detection_and_monitoring/build_detection_stack/SKILL.md) |
| Endpoint telemetry & EDR | `auditd`+Laurel, Falco, `osquery`+Fleet, Sysmon (`sysmon-modular`) | Microsoft Defender for Endpoint, CrowdStrike | [monitor_endpoints](../../detection_and_monitoring/monitor_endpoints/SKILL.md) |
| Network monitoring | Zeek, Suricata, VPC Flow Logs, Arkime | Managed NDR / Security Onion Pro | [monitor_network_traffic](../../detection_and_monitoring/monitor_network_traffic/SKILL.md) |
| Hunting & validation | Sigma + `sigma-cli`, Chainsaw, Atomic & Stratus Red Team | Commercial BAS / managed hunting | [hunt_threats](../../detection_and_monitoring/hunt_threats/SKILL.md), [validate_detections](../../detection_and_monitoring/validate_detections/SKILL.md) |
| DFIR, memory & timelines | Velociraptor, UAC, AVML/WinPmem, Volatility 3, Plaso, Timesketch | KAPE commercial, Magnet AXIOM | [collect_forensic_evidence](../../incident_response/collect_forensic_evidence/SKILL.md), [analyze_memory](../../incident_response/analyze_memory/SKILL.md), [build_forensic_timeline](../../incident_response/build_forensic_timeline/SKILL.md) |
| Phishing & file triage | Python `email` + CyberChef, DIE, FLOSS, `capa`, YARA-X, CAPEv2 | PhishTool Pro, VirusTotal Enterprise | [analyze_phishing_email](../../incident_response/analyze_phishing_email/SKILL.md), [triage_suspicious_file](../../incident_response/triage_suspicious_file/SKILL.md) |
| Config & K8s auditing | Lynis, OpenSCAP, Prowler, Kubescape, `kube-bench`, Kyverno | AWS Security Hub, CIS-CAT Pro | [audit_configuration](../../hardening/audit_configuration/SKILL.md), [harden_kubernetes](../../hardening/harden_kubernetes/SKILL.md) |
| Endpoints & AD / Entra | BitLocker/FileVault, LAPS, Fleet, LuLu, PingCastle, BloodHound CE | Intune, Jamf/Iru, BloodHound Enterprise | [harden_endpoints](../../hardening/harden_endpoints/SKILL.md), [audit_active_directory](../../identity_and_access/audit_active_directory/SKILL.md) |
| Web edge, DNS & email | Caddy/nginx + ModSecurity/Coraza + CRS, CrowdSec, Quad9, AdGuard/Pi-hole | Cloudflare (Free/Pro), AWS WAF + Shield | [protect_web_edge](../../network_defense/protect_web_edge/SKILL.md), [filter_dns_and_egress](../../network_defense/filter_dns_and_egress/SKILL.md), [protect_email_domain](../../network_defense/protect_email_domain/SKILL.md) |
| Backups & resilience | `restic` / BorgBackup, `pgBackRest`, S3 Object Lock | Managed PITR + offsite immutable bucket | [back_up_and_restore](../../data_protection/back_up_and_restore/SKILL.md) |
| Threat intel & lookalikes | CISA KEV, Spamhaus DROP, GreyNoise, abuse.ch, `dnstwist`, `certspotter` | MISP/OpenCTI (high volume), hosted Cert Spotter | [use_threat_intelligence](../../threat_intelligence/use_threat_intelligence/SKILL.md), [monitor_brand_impersonation](../../threat_intelligence/monitor_brand_impersonation/SKILL.md) |
| AI defense & SecOps | OpenTelemetry + OpenLLMetry, MCP Inspector, Cisco `mcp-scanner`, Ollama | Enterprise zero-retention LLM APIs, Elastic Agent Builder MCP | [use_ai_in_security_operations](../../ai_defense/use_ai_in_security_operations/SKILL.md), [harden_mcp_servers](../../ai_defense/harden_mcp_servers/SKILL.md) |

## Steps
1. Name the specific job you are filling (from the table above) and open its paired subdomain skill before installing anything.
2. Check whether an existing tool in your stack already covers the job (for example, Wazuh covers logs, FIM and host vulnerabilities; Trivy covers images, filesystems, IaC and SBOMs).
3. Check the tool's repository and license: active release within the last 12 months, not archived, license compatible with how you deploy it (watch AGPL, SSPL, RPL-1.5 and Non-Profit OSL clauses if offering a commercial service).
4. Check data flow and telemetry: disable opt-out analytics (such as `STEAMPIPE_TELEMETRY=none`), keep confidential files off public sandboxes (VirusTotal, ANY.RUN free, Tria.ge free), and decide on community IP sharing (CrowdSec) before rollout.
5. Deploy with the smallest footprint that proves value (single node, read-only mode, `DetectionOnly` WAF, one canary host) and wire alerts to an owner before expanding.
6. Record the tool, version, owner and next annual review date in your security inventory.

## Decisions
- If no one has ops time to patch and monitor a self-hosted server (SIEM, MDM, sandbox) → use the managed tier with a hard spending or ingest cap instead of running an unmaintained box.
- If a tool is archived or unmaintained (for example `hashicorp/boundary`, Volatility 2, `protectai/llm-guard`, `elastic/mcp-server-elasticsearch`) → do not adopt it; pick the current replacement listed in [the defensive toolbox](../../../../wiki/defensive_security/devsecops/defensive_toolbox.md).
- If a license restricts commercial or consulting use (PingCastle Non-Profit OSL 3.0, KAPE enterprise, TheHive Community) → verify your use case before deploying.
- If unsure → grill the maintainer.
