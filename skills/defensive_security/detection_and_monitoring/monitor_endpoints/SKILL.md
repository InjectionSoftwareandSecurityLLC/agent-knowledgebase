---
name: monitor_endpoints
description: >
  Deploy and tune endpoint telemetry, host-state queries and live-response
  collection across Linux servers, containers and Windows workstations:
  auditd with Laurel, osquery/Fleet, Falco/Tetragon, Sysmon with sysmon-modular,
  Velociraptor, and when to buy commercial EDR. Use when instrumenting hosts
  or selecting an EDR.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/detection_and_monitoring/endpoint_telemetry.md
external: []
---

# Monitor Endpoints

**Use this when:** adding host-level process, file, socket and posture visibility to Linux servers, containers, or Windows/macOS endpoints.

## Rules
- Match telemetry to the asset: use open sensors (`auditd` + Laurel, `osquery`, Falco/Tetragon) on Linux servers/containers if ops capacity exists; buy commercial EDR for employee laptops and Windows/AD estates when you lack 24/7 tuning time.
- On Linux with `auditd`, pair with Laurel so multiline syscall logs normalize to JSON with parent-process (`ppid`) and decoded command lines before shipping.
- On Windows, enable native Process Creation auditing (Event ID 4688 with command line) and PowerShell Script Block Logging alongside Sysmon; always deploy Sysmon with a maintained modular config (`olafhartong/sysmon-modular`), never unfiltered.
- Exclude antivirus and telemetry binaries from scanning each other to prevent CPU feedback loops.
- Keep live-response capability (Velociraptor or read-only SSH collection) ready before an incident ([triage_compromised_host](../../incident_response/triage_compromised_host/SKILL.md)).
- Review off-host telemetry and binary sample-upload policies before deploying commercial EDR on machines holding regulated data ([manage_vendors_and_dpas](../../governance_and_compliance/manage_vendors_and_dpas/SKILL.md)).

## Steps
1. Inventory endpoints by OS and role (Linux VPS, container/Kubernetes node, Windows server/AD, employee laptop) and verify each has a shipping path to your central store ([build_detection_stack](../build_detection_stack/SKILL.md)).
2. Deploy host-state and posture queries (`osqueryd`, managed by Fleet if >5 hosts) for installed packages, users, listening sockets, and persistence locations.
3. Deploy real-time process and file telemetry:
   - **Linux VMs:** enable `auditd` watches ([security_logging](../security_logging/SKILL.md)) + Laurel plugin (or Wazuh agent if using Wazuh).
   - **Containers / Kubernetes:** deploy Falco (default CO-RE eBPF probe) or Cilium Tetragon (if you need kernel-level blocking).
   - **Windows / AD:** enable 4688 + PowerShell logging and install Sysmon with `olafhartong/sysmon-modular` tuned for your AV and software paths.
4. Stage Velociraptor (server or pre-built offline collector) so responders can pull VQL artefacts during triage.
5. Validate fields in your central store: run a benign test command (`curl` or `whoami`) and confirm timestamp, host, user, `pid`, `ppid`, executable path, and full command-line arguments arrive intact.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Host-state SQL queries & inventory | osquery + Fleet | Wazuh agent (if Wazuh is your SIEM) | osquery Apache-2.0/GPL-2.0; Fleet free tier MIT (enterprise features in `ee/`) |
| Linux VM process/file stream | `auditd` + Laurel | Wazuh agent; Sysmon for Linux | Laurel (GPL-3.0) enriches `auditd` into single-line JSON with `ppid`; low kernel risk |
| Container / K8s eBPF runtime security | Falco | Cilium Tetragon (adds syscall blocking); Aqua Tracee | All Apache-2.0; Falco is CNCF graduated; check Tracee release cadence before adopting |
| Windows behavioral telemetry | Sysmon + `olafhartong/sysmon-modular` | Native Windows Security + PowerShell logs alone | `sysmon-modular` (MIT) is actively maintained; `SwiftOnSecurity/sysmon-config` has no commits since 2024-07 |
| Live forensic triage & VQL hunting | Velociraptor | Read-only SSH collector scripts | AGPL-3.0; supports client/server or zero-install offline collector binary |
| Commercial EDR (laptops / Windows fleet) | Microsoft Defender for Endpoint (if M365) | CrowdStrike Falcon; SentinelOne | Paid per seat; ships file/process telemetry off-host to vendor cloud; adds anti-tamper & isolation |

## Decisions
- If you already run Wazuh across Linux and Windows → start with the Wazuh agent before adding separate `auditd`/Laurel or `osquery` pipelines.
- If you need runtime syscall blocking in Kubernetes, not just alerts → choose Cilium Tetragon over Falco.
- If an endpoint holds sensitive customer data or IP and you use commercial EDR → disable automatic unknown-binary uploads or route them under an approved DPA.
- If open-source sensor noise overwhelms your small team on laptops → move workstations to commercial EDR and keep open sensors on Linux servers.
- If unsure → grill the maintainer.
