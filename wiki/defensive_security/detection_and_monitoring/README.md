---
sensitivity: public
---

# Detection and Monitoring

What to record for security, how to turn the records into trustworthy alerts, and how to plant decoys that need no tuning. The matching how-to skills are in [skills/defensive_security/detection_and_monitoring](../../../skills/defensive_security/detection_and_monitoring/README.md). General logging, metrics and alerting for running a service is in [observability](../../engineering/infrastructure/observability.md).

| Article | What it explains |
|---|---|
| [Security Logging and Monitoring](security_logging_and_monitoring.md) | Which events and fields a multi-tenant SaaS logs, what never to log, central storage, retention, tamper resistance, time sync, auditd, journald and cloud audit logs |
| [SIEM and Log Platforms for a Small Team](siem_and_log_platforms.md) | Comparing Wazuh, Elastic Security, Security Onion, OpenSearch, Graylog, Grafana Loki and hosted SIEMs, log shippers (Vector, Fluent Bit), and volume/cost control |
| [Endpoint Telemetry and EDR for a Small Team](endpoint_telemetry.md) | osquery and Fleet, `auditd` with Laurel, eBPF sensors (Falco, Tetragon, Tracee), Sysmon with `sysmon-modular`, Velociraptor, and commercial EDR |
| [Network Security Monitoring for a Small Team](network_security_monitoring.md) | Cloud flow logs vs. taps/mirrors, Zeek, Suricata, Arkime, RITA, encrypted traffic limits and JA4+ fingerprinting |
| [Detection Engineering for a Small Team](detection_engineering.md) | Sigma rules, ATT&CK mapping, the Pyramid of Pain, a starter detection set, testing rules, and alert routing |
| [Threat Hunting for a Small Team](threat_hunting.md) | Hypothesis-driven hunting with ATT&CK, `pySigma`/`sigma-cli`, Chainsaw and Hayabusa for EVTX, stacking, and graduating hunts into detections |
| [Detection Validation and Purple-Team Testing](detection_validation.md) | Detection-as-code CI fixtures, Atomic Red Team, Stratus Red Team, Apache Caldera, and safe purple-team validation loops |
| [Deception and Canaries](deception_and_canaries.md) | Canarytokens and honeytokens: what each detects, a fake tenant row, decoys for agents, and where they alert |
| [Learning Resources for Blue Team, DFIR and Detection](blue_team_learning_resources.md) | Verified YouTube series (SOC, DFIR, threat hunting, cloud defense), free labs and datasets (KC7, BOTS v3, BTLO, CyberDefenders, LetsDefend), and certifications with honest cost notes |
