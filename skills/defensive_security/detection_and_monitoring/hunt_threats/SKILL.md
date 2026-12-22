---
name: hunt_threats
description: >
  Run structured, hypothesis-driven threat hunts over endpoint, network,
  cloud and offline Windows EVTX logs using ATT&CK, pySigma/sigma-cli,
  Chainsaw, Hayabusa and frequency stacking, and graduate findings into
  permanent detections. Use for scheduled hunts or after a KEV advisory.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/detection_and_monitoring/threat_hunting.md
external: []
---

# Hunt Threats

**Use this when:** proactively searching logs or endpoints for attacker behaviour that existing alerts did not catch, or checking whether a newly exploited KEV affected your environment.

## Rules
- Never start a hunt without a written, falsifiable hypothesis tied to a specific ATT&CK technique, crown-jewel asset, or KEV advisory ([manage_vulnerabilities](../../vulnerability_management/manage_vulnerabilities/SKILL.md)).
- Confirm the required log source and fields exist before writing hunt queries; record every missing source as a telemetry gap.
- Run community `experimental`/`test` Sigma rules as hunt queries first, never straight to a pager.
- Keep offline hunts (exported logs, `.evtx` files) local to a controlled workstation; never upload internal logs or command lines to untrusted third-party services.
- Close every hunt with one concrete outcome: documented baseline, incident handoff ([respond_to_security_incident](../../incident_response/respond_to_security_incident/SKILL.md)), new Sigma rule ([write_detections](../write_detections/SKILL.md)), or hardening/logging fix.

## Steps
1. Pick a trigger (weekly 1-hour slot, high-impact asset, or new CISA KEV affecting your stack) and write the hypothesis: *attacker behaviour X leaves evidence Y in source Z*.
2. Check telemetry availability ([security_logging](../security_logging/SKILL.md), [monitor_endpoints](../monitor_endpoints/SKILL.md), [monitor_network_traffic](../monitor_network_traffic/SKILL.md)).
3. Run the hunt using the right tool for your data:
   - **SIEM / central logs:** convert SigmaHQ hunting rules with `sigma convert` (`sigma-cli`) or run least-frequency stacking queries on `(parent_exe, exe)`, CloudTrail callers, or rare user agents.
   - **Exported JSONL / CSV logs:** run `sigma match` locally without needing a SIEM query language.
   - **Offline Windows `.evtx` / forensic artefacts:** run `chainsaw hunt` (with Sigma rules and mappings) or `hayabusa` (for multi-host CSV/JSONL timelines and Sigma v2 correlations).
   - **Zeek network logs:** run RITA for beaconing, long connections, and DNS tunneling.
4. Triage every outlier: separate expected admin/CI automation from unexplained behaviour.
5. Graduate repeatable, low-noise findings into versioned Sigma rules in git with positive/negative CI tests ([validate_detections](../validate_detections/SKILL.md)), or fix the underlying misconfiguration/logging gap.
6. Log the hypothesis, date, query, scope, and outcome in your hunt log so you do not repeat the same manual search.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Convert Sigma hunt rules to SIEM queries | `sigma-cli` (`pySigma`) | Manual SIEM query or `jq` / Python | LGPL-2.1; supports `sigma convert` and local `sigma match` on JSONL/CSV/EVTX |
| Community hunt rule library | `SigmaHQ/sigma` (`experimental`/`test` rules) | Splunk Security Content; Elastic `detection-rules` | DRL 1.1; treat un-tuned rules as hunt queries, not direct alerts |
| Offline Windows `.evtx` + artefact hunting | Chainsaw | Hayabusa (better for multi-host CSV timelines & Sigma v2) | Chainsaw is GPL-3.0 (also parses MFT, Shimcache, SRUM); Hayabusa uses RPL-1.5 |
| Zeek network-log hunting | RITA | Python/DuckDB scripts over `conn.log` / `dns.log` | GPL-3.0; flags periodic beacons, long flows, and DNS tunneling |
| Live fleet-wide host-state hunt | Velociraptor (VQL) | `osquery` / Fleet scheduled queries | AGPL-3.0; collects live artefacts and runs ad-hoc hunts across endpoints |

## Decisions
- If the required log source is missing → stop the query work, file a logging/telemetry task, and mark the gap in your ATT&CK coverage notes.
- If a hunt uncovers active compromise → halt hunting and escalate immediately to [respond_to_security_incident](../../incident_response/respond_to_security_incident/SKILL.md).
- If a hunt produces too many false positives to alert on → fix the root cause (harden config, remove unused tools, restrict egress) instead of tuning an endless rule.
- If you plan to modify and host Hayabusa as a service for others → review its RPL-1.5 license obligations first, or use Chainsaw (GPL-3.0).
- If unsure → grill the maintainer.
