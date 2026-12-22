---
title: Endpoint Telemetry and EDR for a Small Team
summary: "How a small team sees what happens on Linux servers, Windows endpoints and containers: osquery and Fleet, Wazuh agent, Sysmon with sysmon-modular, auditd with Laurel, eBPF sensors (Falco, Tetragon, Tracee), Velociraptor for live response, and when commercial EDR pays for itself."
sensitivity: public
skills:
  - ../../../skills/defensive_security/detection_and_monitoring/monitor_endpoints/SKILL.md
external: []
last_verified: 2026-12-21
---

# Endpoint Telemetry and EDR for a Small Team

> **In short:** Application and cloud logs show who called your API; endpoint telemetry shows what actually ran on your servers and laptops. For a small Linux estate, start with Wazuh's agent (if you run Wazuh) or `auditd` paired with Laurel for structured process trees, plus `osquery` for scheduled host-state queries. Add Falco or Tetragon on container and Kubernetes hosts, Sysmon with `sysmon-modular` on Windows endpoints, Velociraptor for live investigation, and buy commercial EDR if you manage employee laptops or lack time to maintain open sensors.

Host audit configuration basics live in [security logging and monitoring](security_logging_and_monitoring.md#linux-hosts); choosing the central log platform is in [SIEM and log platforms](siem_and_log_platforms.md); preserving evidence after a compromise is in [digital forensics basics](../incident_response/digital_forensics_basics.md). The operational checklist is the [monitor_endpoints](../../../skills/defensive_security/detection_and_monitoring/monitor_endpoints/SKILL.md) skill.

## Three layers of host visibility

Endpoint tools divide into three jobs, and no single lightweight tool covers all three equally well:

1. **Host state and posture.** What packages are installed, which users have SSH keys, what services listen on sockets. `osquery` and Fleet answer this by treating the OS as queryable SQL tables.
2. **Real-time event streams.** Process execution with command lines and parent processes, file writes, outbound sockets, privilege changes. `auditd` plus Laurel, eBPF sensors (Falco, Tetragon, Tracee), Wazuh's agent, and Windows Sysmon provide this stream.
3. **Live response and forensic collection.** Pulling artefacts, memory metadata, browser history, or hunting across hosts during an incident without deploying permanent heavy agents everywhere. Velociraptor is built for this.

Commercial Endpoint Detection and Response (EDR) products combine all three with kernel-level prevention and vendor-maintained detections, at a per-seat monthly price.

## Host-state queries: osquery and Fleet

`osquery` is described in its repository as "a SQL powered operating system instrumentation, monitoring, and analytics framework" available for Linux, macOS, and Windows.[^osquery-readme] Rather than emitting every syscall continuously, "osquery exposes an operating system as a high-performance relational database" whose tables represent running processes, loaded kernel modules, open network connections, users, and file hashes.[^osquery-readme] You run `osqueryi` interactively to inspect a machine, or run `osqueryd` as a daemon to execute scheduled queries and log state differences into your log pipeline.[^osquery-docs] It is dual-licensed (`Apache-2.0 OR GPL-2.0-only`).[^osquery-lic]

Managing scheduled query packs across more than a handful of hosts usually pairs `osqueryd` with **Fleet** (`fleetdm/fleet`). Fleet's documentation states that "The free version of Fleet will always be free, and Fleet is actively maintained with the help of many contributors", while enterprise features sit under a separate `ee/` license in the repository.[^fleet-why][^fleet-lic] Use `osquery` alone (or managed by Fleet) when you want low-overhead compliance and inventory checks across Linux, macOS, and Windows servers without turning on high-volume syscall streams.

## Linux event telemetry: auditd with Laurel vs. eBPF

**auditd and Laurel.** The Linux Audit framework records kernel-audited events, but raw `auditd` output splits a single execution across multiple multiline records with hex-encoded arguments ([security logging](security_logging_and_monitoring.md#linux-hosts)). **Laurel** (`threathunters-io/laurel`, GPL-3.0) runs on the host as an `auditd` plugin and "generates useful, enriched JSON-based audit logs suitable for modern security monitoring setups", decoding command-line arguments and attaching parent-process (`PPID`) context at the source.[^laurel] On standard Linux VMs where `auditd` is already present, `auditd` + Laurel is small, stable, and avoids loading custom kernel modules or eBPF programs.

**eBPF runtime sensors (Falco, Tetragon, Tracee).** On container hosts and Kubernetes clusters, `auditd` lacks container and pod metadata and can add syscall overhead on busy nodes. Three CNCF/open-source eBPF sensors fill that gap, all under Apache-2.0:

- **Falco** (CNCF graduated project) "is a cloud native security tool that provides runtime security across hosts, containers, Kubernetes, and cloud environments", pairing a default CO-RE eBPF probe with YAML detection rules and container/Kubernetes metadata enrichment.[^falco] Pick Falco as the default when you want ready-made runtime alert rules for containers.
- **Cilium Tetragon** hooks kernel functions via eBPF, filters events inside the kernel before crossing to user space, and supports inline enforcement: its overview notes that "when an application changes its privileges we can create a policy to trigger an alert or even kill the process before it has a chance to complete the syscall and potentially run additional syscalls."[^tetragon] Pick Tetragon when you run Cilium or need kernel-level blocking alongside observability.
- **Aqua Tracee** is "a runtime security and observability tool that helps you understand how your system and applications behave using eBPF technology", tracking syscalls, process lineage, file operations, and network activity for containers and hosts.[^tracee] Note that Tracee's latest tagged release (`v0.24.1`) dates from November 2025 while commits continue through December 2026, so check release cadence before standardizing on it.[^repos]

**Wazuh agent.** If you chose Wazuh as your SIEM ([SIEM and log platforms](siem_and_log_platforms.md)), its single agent already handles log collection, file integrity monitoring, and configuration assessment across Linux, macOS, and Windows, so you do not need a separate stack unless you want eBPF container enforcement or SQL-based fleet queries.

## Windows and Active Directory telemetry

Windows endpoints and Active Directory servers require more than default Windows Event Logs, because default settings omit command-line arguments and detailed process lineage.

**Native Windows auditing.** Enable **Audit Process Creation** (Event ID 4688) with command-line inclusion, alongside PowerShell logging (Script Block Logging and Module Logging). Microsoft's documentation notes that Audit Process Creation "determines whether the operating system generates audit events when a process is created" and records who ran a program, when, and with what options and parameters, at medium-to-high event volume.[^win-proc][^win-ps]

**Sysmon and sysmon-modular.** Microsoft Sysinternals **System Monitor (Sysmon)** is a Windows system service and device driver that logs detailed process creation (Event ID 1, including file hashes), network connections (Event ID 3), file creation time changes (Event ID 2), and service state changes (Event ID 4).[^sysmon] Sysmon also has a Linux port, though on Linux `auditd` + Laurel or Falco is usually a better fit.[^sysmon]

Sysmon's default logging without a filter floods the event log, so pair it with a maintained configuration file:

- **olafhartong/sysmon-modular** (MIT) is the maintained default: it organizes rules into "[s]mall XML modules" mapped to MITRE ATT&CK and includes a Go CLI to validate and build profile-specific configs for workstations, servers, and domain controllers.[^sysmon-mod]
- **SwiftOnSecurity/sysmon-config** is the classic single-file starter config and self-documented tutorial, which `sysmon-modular` credits as its inspiration.[^swift][^sysmon-mod] However, as of December 2026 the SwiftOnSecurity repository has no releases and no commits since July 2024, so treat it as a reference and deploy `sysmon-modular` (tuned for your antivirus exclusions) in production.[^repos]

## Live response and forensic triage: Velociraptor

Always-on telemetry rarely captures everything an investigator wants during an incident (deleted-file metadata, scheduled tasks, browser extensions, prefetch files, or ad-hoc YARA scans). **Velociraptor** (`Velocidex/velociraptor`, AGPL-3.0) is "a tool for collecting host based state information using The Velociraptor Query Language (VQL) queries."[^velo-readme][^velo-lic] You can run it as a client/server deployment for fleet-wide hunting and host quarantine, or run `velociraptor gui` locally to build a standalone offline collector binary for triaging a suspect machine without pre-installed agents.[^velo-readme][^velo-docs]

## Commercial EDR: when to buy

For a small team managing **employee laptops** (macOS/Windows) or **Active Directory**, building and tuning DIY endpoint prevention is rarely worth the maintenance cost. Open sensors detect and log; they do not reliably block ransomware or memory-injection payloads before execution, and they lack anti-tamper protection if an attacker gains local admin.

Established commercial options include **Microsoft Defender for Endpoint** (natural if you already license Microsoft 365 / Entra ID), **CrowdStrike Falcon Insight XDR** (offers managed 24/7 MDR add-ons via Falcon Complete), and **SentinelOne** (vendor page returned HTTP 429 during fetch on 2026-12-21, so check current packaging directly).[^mde][^cs] Keep DIY open telemetry for your Linux production servers and containers if budget is tight, and prioritize commercial EDR on user workstations first.

## Checking telemetry before you rely on it

A telemetry pipeline is only useful if the fields your detection rules expect actually arrive intact. The script below verifies that a JSON log stream (matching the shape produced by Laurel or normalized `osqueryd` output) includes the minimum fields needed for process-lineage and actor attribution before forwarding rules run against it.

<!-- check: run -->
```python
import json

SAMPLE_EVENTS = [
    json.dumps({
        "ts": "2026-12-21T10:00:00Z",
        "host": "app-prod-01",
        "event_type": "execve",
        "pid": 4112,
        "ppid": 4090,
        "uid": 1001,
        "exe": "/usr/bin/curl",
        "parent_exe": "/usr/bin/python3",
        "argv": ["curl", "-s", "https://example.invalid/payload"],
    }),
    json.dumps({
        "ts": "2026-12-21T10:01:00Z",
        "host": "app-prod-01",
        "event_type": "execve",
        "pid": 4115,
        "exe": "/bin/sh",
    }),
]

REQUIRED_FIELDS = ("ts", "host", "event_type", "pid", "ppid", "uid", "exe", "parent_exe", "argv")


def check_telemetry(lines):
    issues = []
    for idx, line in enumerate(lines, 1):
        event = json.loads(line)
        missing = [f for f in REQUIRED_FIELDS if f not in event or event[f] in (None, "")]
        if missing:
            issues.append((idx, missing))
    return issues


problems = check_telemetry(SAMPLE_EVENTS)
print(f"checked {len(SAMPLE_EVENTS)} events, {len(problems)} incomplete")
for idx, missing in problems:
    print(f"event {idx} missing: {', '.join(missing)}")
```

Output:

<!-- check: output -->
```
checked 2 events, 1 incomplete
event 2 missing: ppid, uid, parent_exe, argv
```

Here is an `osquery` scheduled-query snippet to detect unexpected listening sockets on a Linux host; it needs `osqueryi` or `osqueryd` to run.

<!-- check: skip: needs osquery -->
```sql
SELECT p.name, p.path, p.pid, lp.port, lp.address, lp.protocol
FROM listening_ports lp
JOIN processes p ON lp.pid = p.pid
WHERE lp.address NOT IN ('127.0.0.1', '::1')
  AND lp.port != 0;
```

## Where data leaves your control

Self-hosted `osquery` + Fleet, `auditd` + Laurel, Falco, Tetragon, and Velociraptor keep telemetry on infrastructure you control. Commercial EDR agents continuously ship metadata off-host: Microsoft documents that Defender for Endpoint stores file names, sizes, hashes, process data, registry data, network connections, and software inventory in customer-segregated Azure tenants (retained 180 days in the portal and 30 days in advanced hunting), and notes that file samples or telemetry can touch cloud analysis services.[^mde-priv] If your endpoints handle regulated personal data or sensitive source code, review sample-submission settings, data residency, and your DPA before enabling automated file uploads ([manage vendors and DPAs](../../../skills/defensive_security/governance_and_compliance/manage_vendors_and_dpas/SKILL.md)).

## Tool landscape

Maturity is as of 2026-12-21 from each project's repository via the GitHub API (`archived` status, latest release tag and date, and last push date).[^repos]

| Tool | What it is | License | Maintainer | Maturity as of 2026-12 |
|---|---|---|---|---|
| osquery | SQL-based OS telemetry agent | Apache-2.0 or GPL-2.0-only[^osquery-lic] | osquery / Linux Foundation | `5.24.1`, 2026-10-29; active, commits to 2026-12-21[^repos] |
| Fleet | osquery fleet manager | MIT Expat (`ee/` separate)[^fleet-lic] | Fleet Device Management | `fleet-v5.0.1`, 2026-12-19; active[^repos] |
| Sysmon | Windows system monitor driver/service | Freeware (Microsoft Sysinternals) | Microsoft | Active Sysinternals tool[^sysmon] |
| sysmon-modular | Modular Sysmon XML configs | MIT[^repos] | Olaf Hartong | `configs-a45dedb13a43`, 2026-10-14; active[^repos] |
| SwiftOnSecurity/sysmon-config | Legacy single-file Sysmon starter config | Unspecified in repo[^repos] | SwiftOnSecurity | No releases; last commit 2024-07-03 (reference only)[^repos] |
| Laurel | `auditd` JSON enrichment plugin | GPL-3.0[^repos] | ThreatHunters.io | `v0.8.3`, 2026-12-14; active, commits to 2026-12-21[^repos] |
| Falco | eBPF runtime security agent | Apache-2.0[^repos] | CNCF graduated project[^falco] | `0.45.2`, 2026-10-29; active, commits to 2026-12-21[^repos] |
| Cilium Tetragon | eBPF observability and enforcement | Apache-2.0[^repos] | Cilium / CNCF | `v1.8.0`, 2026-10-30; active, commits to 2026-12-21[^repos] |
| Aqua Tracee | eBPF runtime security and forensics | Apache-2.0[^repos] | Aqua Security | `v0.24.1`, 2025-11-19; active, commits to 2026-12-01[^repos] |
| Velociraptor | VQL endpoint visibility and DFIR | AGPL-3.0[^velo-lic] | Rapid7 / Velocidex | `v0.77.5`, 2026-12-17; active, commits to 2026-12-21[^repos] |
| Defender for Endpoint / CrowdStrike / SentinelOne | Commercial EDR platforms | Commercial | Microsoft / CrowdStrike / SentinelOne | Commercial SaaS offerings[^mde][^cs] |

## Common traps

- **Deploying Sysmon without a tuned config.** Unfiltered Sysmon fills disks and SIEM quotas with harmless OS noise.
- **Relying on `auditd` alone without command-line decoding or parent context.** Hex-encoded arguments and missing `ppid` chains slow triage to a crawl.
- **Forgetting antivirus exclusions on Sysmon or eBPF agents.** Security tools scanning each other create feedback loops and high CPU load.
- **Treating open telemetry as prevention.** Logging that a binary ran does not kill a ransomware process; pair telemetry with host hardening ([linux host hardening](../hardening/linux_host_hardening.md)) or use Tetragon/commercial EDR where blocking is required.

## Further reading

- [SIEM and log platforms](siem_and_log_platforms.md): where endpoint telemetry lands and how to control ingest cost.
- [Security logging and monitoring](security_logging_and_monitoring.md): `auditd` watch rules and application-level events.
- [Digital forensics basics](../incident_response/digital_forensics_basics.md): preserving volatile host evidence during an incident.

## References

[^osquery-readme]: osquery contributors, *README*, osquery/osquery repository. https://raw.githubusercontent.com/osquery/osquery/master/README.md (accessed 2026-12-21).
[^osquery-docs]: osquery, *Welcome to osquery*, osquery Documentation. https://osquery.readthedocs.io/en/stable/ (accessed 2026-12-21).
[^osquery-lic]: osquery contributors, *LICENSE*, osquery/osquery repository. https://raw.githubusercontent.com/osquery/osquery/master/LICENSE (accessed 2026-12-21).
[^fleet-why]: Fleet Device Management, *Why Fleet*, Fleet Documentation. https://fleetdm.com/docs/get-started/why-fleet (accessed 2026-12-21).
[^fleet-lic]: Fleet Device Management, *LICENSE*, fleetdm/fleet repository. https://raw.githubusercontent.com/fleetdm/fleet/main/LICENSE (accessed 2026-12-21).
[^laurel]: ThreatHunters.io, *README*, threathunters-io/laurel repository. https://raw.githubusercontent.com/threathunters-io/laurel/master/README.md (accessed 2026-12-21).
[^falco]: The Falco Project, *Falco Documentation*. https://falco.org/docs/ (accessed 2026-12-21).
[^tetragon]: Cilium, *Overview*, Tetragon Documentation. https://tetragon.io/docs/overview/ (accessed 2026-12-21).
[^tracee]: Aqua Security, *Tracee Documentation*. https://aquasecurity.github.io/tracee/latest/ (accessed 2026-12-21).
[^win-proc]: Microsoft, *Audit Process Creation*, Microsoft Learn. https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/audit-process-creation (accessed 2026-12-21).
[^win-ps]: Microsoft, *about_Logging_Windows*, Microsoft Learn. https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_logging_windows (accessed 2026-12-21).
[^sysmon]: Microsoft, *Sysmon - Sysinternals*, Microsoft Learn. https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon (accessed 2026-12-21).
[^sysmon-mod]: Olaf Hartong, *README*, olafhartong/sysmon-modular repository. https://raw.githubusercontent.com/olafhartong/sysmon-modular/master/README.md (accessed 2026-12-21).
[^swift]: SwiftOnSecurity, *README*, SwiftOnSecurity/sysmon-config repository. https://raw.githubusercontent.com/SwiftOnSecurity/sysmon-config/master/README.md (accessed 2026-12-21).
[^velo-readme]: Velocidex / Rapid7, *README*, Velocidex/velociraptor repository. https://raw.githubusercontent.com/Velocidex/velociraptor/master/README.md (accessed 2026-12-21).
[^velo-docs]: Velocidex / Rapid7, *What is Velociraptor?*, Velociraptor Documentation. https://docs.velociraptor.app/docs/overview/ (accessed 2026-12-21).
[^velo-lic]: Velocidex / Rapid7, *LICENSE*, Velocidex/velociraptor repository. https://raw.githubusercontent.com/Velocidex/velociraptor/master/LICENSE (accessed 2026-12-21).
[^mde]: Microsoft, *Microsoft Defender for Endpoint*, Microsoft Learn. https://learn.microsoft.com/en-us/defender-endpoint/microsoft-defender-endpoint (accessed 2026-12-21).
[^mde-priv]: Microsoft, *Microsoft Defender for Endpoint data storage and privacy*, Microsoft Learn. https://learn.microsoft.com/en-us/defender-endpoint/data-storage-privacy (accessed 2026-12-21).
[^cs]: CrowdStrike, *Falcon Insight XDR*. https://www.crowdstrike.com/en-us/products/endpoint-security/falcon-insight-edr/ (accessed 2026-12-21).
[^repos]: Repository metadata (archived flag, license identifier, last push date) and latest release data retrieved via the GitHub API on 2026-12-21 for osquery/osquery, fleetdm/fleet, olafhartong/sysmon-modular, SwiftOnSecurity/sysmon-config, threathunters-io/laurel, falcosecurity/falco, cilium/tetragon, aquasecurity/tracee, and Velocidex/velociraptor. https://github.com (accessed 2026-12-21).
