---
title: The Defensive Security Toolbox
summary: "A domain-wide map of established, maintained defensive security tools as of December 2026: what to pick first for a small SaaS or blue team, realistic paid alternatives, data-flow caveats, and retired tools to avoid."
sensitivity: public
skills:
  - ../../../skills/defensive_security/devsecops/choose_defensive_tools/SKILL.md
  - ../../../skills/defensive_security/devsecops/secure_saas_baseline/SKILL.md
external:
  - path: ../../../skills/offensive_security/SKILL.md
    by: author
    summary: >
      Offensive security tools and attack techniques live in the security
      domain; this toolbox lists defensive tools and defensive validation only.
last_verified: 2026-12-21
---

# The Defensive Security Toolbox

> **In short:** A small team does not need twenty security products. Start with a small set of established, actively maintained open-source defaults—Trivy/OSV-Scanner in CI, Wazuh or Loki+Vector for logs, `auditd`+Laurel or Falco on Linux, Velociraptor and Volatility 3 for DFIR, Prowler and Lynis for audits, Caddy/ModSecurity/CrowdSec at the edge, `restic` with immutable storage for backups—and spend money where it buys real leverage (commercial EDR on employee laptops, a managed DDoS edge, or hosted SIEM when nobody has ops time).

This page pulls together the tool choices across every subdomain of `defensive_security`. For exact release versions, license texts, primary-source citations and deeper configuration tradeoffs, follow the linked landscape article in each section. The selection procedure is in [choose_defensive_tools](../../../skills/defensive_security/devsecops/choose_defensive_tools/SKILL.md); the ordered rollout for a small product is in [secure_saas_baseline](../../../skills/defensive_security/devsecops/secure_saas_baseline/SKILL.md).

## How tools earn a default slot

Every default listed here meets four criteria verified against its project repository and documentation in December 2026:

1. **Actively maintained:** not archived, with recent releases or active maintenance from an established foundation, vendor, government agency or broad community. Newer or single-maintainer projects are marked *emerging* or *single-maintainer* rather than defaults.
2. **Free and self-hostable where practical:** a solo builder or small team can run it on Linux, Docker or GitHub Actions without a sales call, with Windows and Active Directory equivalents named where they matter.
3. **Clear data boundaries:** you know before deployment whether it uploads files, shares attacker IPs or sends usage telemetry off your network.
4. **Defensive scope:** adversary-emulation tools (Atomic Red Team, Stratus Red Team, Apache Caldera) appear here only for testing your own detections; offensive tooling belongs in the [security domain](../../../skills/offensive_security/SKILL.md).

## Starter stack for a small SaaS (minimal footprint)

If you are one to five engineers running a web app on Linux/Docker, Postgres/Supabase, GitHub Actions and a cloud provider, five additions cover most of the ground before you ever need specialized platforms:

1. **CI & dependencies:** GitHub Dependabot + OSV-Scanner + Trivy + Gitleaks in pull requests ([pipeline security gates](../../../skills/defensive_security/devsecops/pipeline_security_gates/SKILL.md)).
2. **Edge, DNS & email:** Cloudflare (Free) or Caddy + CrowdSec at the edge, Quad9 on laptops, and SPF/DKIM/DMARC to `p=reject` ([email domain protection](../network_defense/email_domain_protection.md)).
3. **Host & cloud baseline:** `unattended-upgrades`, Tailscale for admin access, Prowler on the cloud account and Lynis on hosts ([hardening benchmarks and auditing](../hardening/hardening_benchmarks_and_auditing.md)).
4. **Logs & alerts:** Vector shipping structured JSON and `auditd`+Laurel to Wazuh (all-in-one) or Grafana Loki, plus Canarytokens for tripwires ([SIEM and log platforms](../detection_and_monitoring/siem_and_log_platforms.md)).
5. **Backups & triage readiness:** `restic` + `pgBackRest` (or offsite `pg_dump`) to S3 Object Lock, plus UAC / Velociraptor offline collector ready before an incident ([backup and ransomware resilience](../data_protection/backup_and_ransomware_resilience.md), [DFIR toolkit](../incident_response/dfir_toolkit.md)).

## Full map by subdomain

### Vulnerability management and patching
Detailed tables and maturity checks: [vulnerability scanning tools](../vulnerability_management/vulnerability_scanning_tools.md), [patch management](../vulnerability_management/patch_management.md), [SBOMs and VEX](../vulnerability_management/sboms_and_vex.md).

| Job | Default | Alternatives | Paid / managed path |
|---|---|---|---|
| Dependency & lockfile scanning | OSV-Scanner | Trivy, Dependabot alerts | GitHub Advanced Security |
| Container image & IaC scanning | Trivy | Grype (images/SBOMs), Checkov | Commercial container registries |
| Host & network vulnerability scanning | Wazuh agent (authenticated) | Greenbone Community (OpenVAS), Nuclei (own assets only) | Tenable Nessus, Qualys, Rapid7 InsightVM |
| Web app scanning | OWASP ZAP | Burp Suite Community (manual) | Burp Suite Pro / commercial DAST |
| Findings tracker & SBOM / VEX | DefectDojo, Syft, OpenVEX (`vexctl`) | Dependency-Track, GitHub Security tab | Commercial ASPM |
| Patching & dependency bots | `unattended-upgrades`/`dnf-automatic`, `needrestart`, Dependabot | Renovate (grouped/cross-forge), Windows Update for Business | Ubuntu Pro Livepatch (>5 hosts), Windows Autopatch |

### Detection, monitoring and validation
Detailed tables and maturity checks: [SIEM and log platforms](../detection_and_monitoring/siem_and_log_platforms.md), [endpoint telemetry](../detection_and_monitoring/endpoint_telemetry.md), [network security monitoring](../detection_and_monitoring/network_security_monitoring.md), [threat hunting](../detection_and_monitoring/threat_hunting.md), [detection validation](../detection_and_monitoring/detection_validation.md).

| Job | Default | Alternatives | Paid / managed path |
|---|---|---|---|
| SIEM / central log platform | Wazuh (mixed hosts) or Grafana Loki (logs-only) | Elastic Security, OpenSearch Security Analytics, Security Onion (NSM bundle), Graylog Open | Microsoft Sentinel, Datadog Cloud SIEM, Splunk, Panther |
| Log shipping & filtering | Vector | Fluent Bit (Kubernetes), Elastic Agent/Beats, Grafana Alloy | Managed cloud log agents |
| Host state & Linux events | `osquery`+Fleet, `auditd`+Laurel | Wazuh agent, Falco / Cilium Tetragon / Tracee (containers/K8s) | Microsoft Defender for Endpoint, CrowdStrike, SentinelOne |
| Windows behavioral telemetry | Sysmon + `olafhartong/sysmon-modular` | Native Event ID 4688 + PowerShell Script Block Logging | Commercial EDR (strongly preferred for laptops) |
| Network visibility & IDS | Zeek, Suricata, VPC Flow Logs | Arkime (full PCAP), RITA (beaconing), JA4 fingerprints | Managed NDR / cloud traffic mirroring |
| Rules, hunting & validation | Sigma + `sigma-cli` (`pySigma`), Chainsaw, Atomic Red Team, Stratus Red Team | Hayabusa (check RPL-1.5 license), Apache Caldera (Incubating) | Commercial BAS / managed detection |
| Deception & tripwires | Canarytokens (`canarytokens.org`) | OpenCanary, self-hosted `canarytokens-docker` | Thinkst Canary appliances |

### Incident response and DFIR
Detailed tables and maturity checks: [DFIR toolkit](../incident_response/dfir_toolkit.md), [memory forensics](../incident_response/memory_forensics.md), [timeline analysis](../incident_response/timeline_analysis.md), [phishing analysis](../incident_response/phishing_analysis.md), [malware triage for defenders](../incident_response/malware_triage_for_defenders.md), [tabletop exercises](../incident_response/tabletop_exercises.md).

| Job | Default | Alternatives | Paid / managed path |
|---|---|---|---|
| Forensic collection | Velociraptor offline collector (multi-OS/Windows), UAC (Unix/Linux) | AWS EBS snapshots + CloudTrail, KapeFiles targets | KAPE (paid commercial license) |
| Memory capture & analysis | AVML (Linux), WinPmem (Windows), Volatility 3 + `dwarf2json` | LiME (LKM fallback), MemProcFS (Windows) | Magnet DumpIt / commercial IR suites |
| Timeline building | Plaso (`log2timeline`) + Timesketch, Hayabusa (EVTX) | Chainsaw, Eric Zimmerman CLI tools (`EvtxECmd`, `MFTECmd`) | Commercial forensic suites |
| Phishing & static file triage | Python `email` + CyberChef, `urlscan.io` (`Private`), DIE, FLOSS, `capa`, YARA-X | PhishTool Community, CAPEv2 (self-hosted sandbox) | VirusTotal Enterprise, PhishTool Pro, ANY.RUN / Tria.ge paid |
| Case tracking & exercises | Shared off-band doc (1–5 people) or DFIR-IRIS; CISA CTEPs | Backdoors & Breaches (card game), Microsoft-Extractor-Suite, GAM | TheHive paid / StrangeBee |

### Hardening and identity
Detailed tables and maturity checks: [hardening benchmarks and auditing](../hardening/hardening_benchmarks_and_auditing.md), [endpoint hardening](../hardening/endpoint_hardening.md), [Kubernetes security](../hardening/kubernetes_security.md), [active directory and Entra ID security](../identity_and_access/active_directory_security.md).

| Job | Default | Alternatives | Paid / managed path |
|---|---|---|---|
| Host, Docker & cloud auditing | Lynis, `docker-bench-security`, Prowler CLI | OpenSCAP + ComplianceAsCode, Steampipe+Powerpipe, Microsoft SCT, mSCP | AWS Security Hub CSPM, CIS-CAT Pro |
| Endpoint MDM & controls | Fleet (free tier) + `osquery`, BitLocker/FileVault/LUKS, Windows LAPS/ASR, LuLu+BlockBlock | Santa (macOS allowlisting), HardeningKitty | Fleet Premium, Microsoft Intune, Jamf Pro, Iru (formerly Kandji) |
| Kubernetes security | Kubescape, `kube-bench`, Kyverno, External Secrets Operator, Cosign, Falco | OPA Gatekeeper, Sealed Secrets, Notation | Managed cloud K8s security add-ons |
| Active Directory & Entra ID | PingCastle (internal use), BloodHound CE + SharpHound | Semperis Purple Knight (freeware, registration) | PingCastle Enterprise/MSP, BloodHound Enterprise, Entra ID PIM (P2) |
| Admin accounts, ZTNA & IAM | Bitwarden/Vaultwarden + FIDO2 keys, Tailscale + Pomerium, AWS IAM Access Analyzer + Cloudsplaining | KeePassXC, Headscale, NetBird, Teleport CE, `iamlive`, Parliament | 1Password, Cloudflare Access (>50 users), AWS IAM unused-access analyzer |

### Network edge, email and data protection
Detailed tables and maturity checks: [web application firewalls](../network_defense/web_application_firewalls.md), [protective DNS and egress](../network_defense/protective_dns_and_egress.md), [email domain protection](../network_defense/email_domain_protection.md), [backup and ransomware resilience](../data_protection/backup_and_ransomware_resilience.md).

| Job | Default | Alternatives | Paid / managed path |
|---|---|---|---|
| Web edge, WAF & IP banning | Caddy or nginx + OWASP ModSecurity v3 / Coraza + OWASP CRS v4 + CrowdSec | Traefik, BunkerWeb, `fail2ban` (zero telemetry) | Cloudflare (Free/Pro), AWS WAF + Shield |
| Protective DNS & egress | Quad9 (clients), AdGuard Home / Pi-hole + Unbound (self-hosted), `nftables`/K8s `NetworkPolicy` | Cloudflare `1.1.1.2`, NextDNS, Cilium (`toFQDNs`), CISA/NCSC PDNS (eligible orgs) | Cloudflare Gateway, commercial DNS filtering |
| Email domain & DMARC reports | SPF + DKIM + DMARC (`p=reject`, RFC 9989) + MTA-STS/TLS-RPT; Cloudflare DMARC Management | `parsedmarc` (single-maintainer OSS) | Valimail, Dmarcian, OnDMARC |
| Network firewalls & exposure | `nftables`/`ufw`, OPNsense, `nmap`, `crt.sh` + `subfinder` + `httpx`, Shodan/Censys | pfSense CE, `naabu`, `reNgine` | Managed cloud firewalls / ASM platforms |
| Backups, encryption & RLS | `restic`, `pgBackRest` / `pg_dump`, S3 Object Lock, Postgres RLS, AWS/GCP KMS, `age`/SOPS | BorgBackup 1.4.x, Kopia, WAL-G, `pgcrypto` | Managed PITR + offsite immutable bucket |

### Threat intelligence and AI defense
Detailed tables and maturity checks: [free threat intel sources](../threat_intelligence/free_threat_intel_sources.md), [lookalike domains](../threat_intelligence/lookalike_domains.md), [AI in security operations](../ai_defense/ai_in_security_operations.md).

| Job | Default | Alternatives | Paid / managed path |
|---|---|---|---|
| Threat feeds & IOC lookup | CISA KEV + Advisories, Spamhaus DROP, GreyNoise Community, abuse.ch URLhaus/ThreatFox | AlienVault OTX, MalwareBazaar; MISP or OpenCTI (only at volume) | Spamhaus commercial feeds, commercial CTI |
| Lookalike & CT monitoring | `dnstwist`, `SSLMate/certspotter` | `openSquat`, `crt.sh`, `certstream-server-go` | Hosted Cert Spotter, brand-protection SaaS |
| AI SecOps, tracing & MCP | Local Ollama / zero-retention API, OpenTelemetry + OpenLLMetry, MCP Inspector, Cisco `mcp-scanner` | Langfuse (self-hosted), Arize Phoenix, Snyk `agent-scan`; *emerging:* Elastic Agent Builder MCP, Vigil, AiSOC | Enterprise zero-retention LLM APIs |

## Data-flow and licensing traps to check first

Before deploying a tool from any table above, check four recurring traps documented in the subdomain articles:

- **Public uploads:** VirusTotal free tier shares uploaded files with paying subscribers; free tiers of ANY.RUN, Tria.ge and Hybrid Analysis publish submissions publicly; `urlscan.io` defaults to public unless set to `Private`. Hash-lookup first, and self-host CAPEv2 for confidential samples.
- **Default telemetry and community sharing:** Steampipe collects usage telemetry unless `STEAMPIPE_TELEMETRY=none` is set; CrowdSec shares attacker IP and scenario metadata with its Central API by default; Cosign keyless mode writes signer identity to the public Rekor transparency log (use your own keys/KMS for private images).
- **Commercial / service-provider license boundaries:** PingCastle Community (Non-Profit OSL 3.0) allows internal use in for-profit companies but forbids paid client assessments without a commercial license; KAPE requires a commercial license for commercial work; TheHive Community is non-commercial only; Hayabusa uses RPL-1.5; Graylog Open and Elastic Enterprise tiers restrict features behind SSPL/Elastic licenses.
- **Unmaintained or retired tools (do not adopt for new deployments):** `hashicorp/boundary` (archived November 2026), Volatility 2 (archived — use Volatility 3), `protectai/llm-guard` (archived), `elastic/mcp-server-elasticsearch` (deprecated — use Elastic Agent Builder MCP), WSUS (deprecated for new Windows estates — use Windows Update client policies / Autopatch), `kpatch` (maintenance mode from Linux 6.19 — use vendor livepatch or upstream `klp-build`), `SwiftOnSecurity/sysmon-config` (reference only, unupdated since 2024 — use `olafhartong/sysmon-modular`), and `CyLR` (dormant — use Velociraptor or UAC).

## Further reading

- [Learning resources for DevSecOps and AI security](learning_resources.md): courses, books and talks for builders and small SaaS teams.
- [Learning resources for blue team, DFIR and detection](../detection_and_monitoring/blue_team_learning_resources.md): verified YouTube series, free labs, public datasets and certifications.
- [DevSecOps overview](devsecops_overview.md): why process and configuration baselines come before buying tools.
