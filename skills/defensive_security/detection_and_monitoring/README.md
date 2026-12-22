---
sensitivity: public
---

# Detection and Monitoring

Procedures for recording security events, detecting attacks and planting decoys. The explanations are in [wiki/defensive_security/detection_and_monitoring](../../../wiki/defensive_security/detection_and_monitoring/README.md). General service logging and alerting is in [add_observability](../../engineering/infrastructure/add_observability/SKILL.md).

| Skill | Use when |
|---|---|
| [security_logging](security_logging/SKILL.md) | Deciding what a service logs for security, where it goes, how long it stays and how it is protected |
| [build_detection_stack](build_detection_stack/SKILL.md) | Choosing, sizing and controlling the cost of a SIEM/log platform and log shippers for a small team |
| [monitor_endpoints](monitor_endpoints/SKILL.md) | Deploying endpoint telemetry (`osquery`, `auditd`/Laurel, Falco/Tetragon, Sysmon, Velociraptor) or choosing commercial EDR |
| [monitor_network_traffic](monitor_network_traffic/SKILL.md) | Monitoring network traffic with cloud flow logs, Zeek, Suricata, Arkime, RITA and JA4+ |
| [write_detections](write_detections/SKILL.md) | Turning logs into alert rules (Sigma), testing them, and routing the alerts |
| [hunt_threats](hunt_threats/SKILL.md) | Running hypothesis-driven threat hunts with `sigma-cli`, Chainsaw, Hayabusa and frequency stacking |
| [validate_detections](validate_detections/SKILL.md) | Testing logging and detections via CI fixtures, Atomic Red Team, Stratus Red Team and Apache Caldera |
| [deploy_canaries](deploy_canaries/SKILL.md) | Planting honeytokens, canary tokens or a fake tenant as tripwires |
