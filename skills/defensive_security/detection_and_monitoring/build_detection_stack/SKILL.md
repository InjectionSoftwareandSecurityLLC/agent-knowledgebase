---
name: build_detection_stack
description: >
  Choose, size, deploy and control the ingest cost of a SIEM or central log
  platform and log shippers for a small team. Use when standing up security
  log storage, picking between Wazuh, Elastic Security, Loki, Security Onion,
  OpenSearch, Graylog or hosted SIEMs, or curbing log volume bills.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/detection_and_monitoring/siem_and_log_platforms.md
external: []
---

# Build a Detection Stack

**Use this when:** standing up a central platform to collect, search and alert on security logs for a small team.

## Rules
- Define what to log before picking a platform ([security_logging](../security_logging/SKILL.md)); estimate daily GB before committing to a host or hosted contract.
- Ingest high-value sources first: identity/authentication, cloud audit logs, host auth and process execution, application audit events, then DNS/proxy, and bulk flow logs last.
- Filter and trim noise at the shipper before events leave the host; never drop authentication, authorization or admin events.
- Start with a single node (Wazuh all-in-one or one log store); do not build a multi-node cluster before volume demands it.
- Keep detections portable in Sigma YAML ([write_detections](../write_detections/SKILL.md)) unless committed to a single vendor's ecosystem.
- Put the platform behind zero-trust admin access ([zero_trust_access](../../identity_and_access/zero_trust_access/SKILL.md)), keep ingest credentials append-only, and alert on sudden volume spikes or silence.
- Treat any hosted SIEM as a personal-data processor in your vendor register ([manage_vendors_and_dpas](../../governance_and_compliance/manage_vendors_and_dpas/SKILL.md)).

## Steps
1. Measure one week of raw log counts and average event bytes from your highest-priority sources; calculate 30–90 day hot storage and 1-year archive storage.
2. Pick the platform from the Tools table that matches your estate and ops time (default: Wazuh all-in-one for mixed hosts with zero software budget, or Grafana Loki for cloud/app logs-only).
3. Pick a shipper (Vector by default, Fluent Bit on Kubernetes, or the platform's own agent) and configure source-side filtering, JSON formatting, and S3/object archive routing.
4. Set retention tiers (30–90 days searchable hot, ~365 days compressed archive unless law or contract requires more) and configure daily ingest caps or volume-spike alerts.
5. Verify end-to-end: send a test auth failure and admin action from a host, confirm it lands normalized in the store within seconds, and verify no secrets leaked in raw fields.
6. Stand up silence alerting and your starter detection rules ([write_detections](../write_detections/SKILL.md)).

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Full SIEM + host agent (Linux/Windows, small team) | Wazuh | Elastic Security (watch free vs Platinum tiers); OpenSearch Security Analytics (Apache-2.0) | Free/OSS (GPLv2/AGPLv3/Apache-2.0); all-in-one handles up to 100 agents; optional Wazuh Cloud paid SaaS |
| Network-first SIEM + sensor bundle | Security Onion | Zeek + Suricata feeding Elastic or Wazuh | Free (Elastic License 2.0); needs ≥24 GB RAM / 4 cores; best for office, lab or colo taps |
| Low-cost logs-only store (cloud/app logs) | Grafana Loki | Graylog Open (SSPLv1; security features mostly paid) | AGPL-3.0; indexes labels only, chunks in S3; pair with Sigma + LogQL or pySigma backend |
| Hosted SIEM (low ops overhead) | Microsoft Sentinel (if M365/Azure) | Datadog Cloud SIEM; Splunk; Panther (detection-as-code) | Paid per GB/host; set daily ingest caps before enabling noisy sources; check free trials |
| Log shipper and edge filter | Vector | Fluent Bit (Apache-2.0, K8s); Elastic Agent/Beats; Grafana Alloy | Vector is MPL-2.0 (Rust); drops noise and splits to SIEM + S3 archive at the host |

## Decisions
- If no one on the team has time to patch and monitor a self-hosted SIEM → choose a hosted option with an ingest cap, or Loki with minimal managed storage.
- If you already run OpenSearch and want Sigma-native rules without Elastic licensing limits → use OpenSearch Security Analytics.
- If a vendor's free tier lacks a response or anomaly feature you rely on → verify the feature matrix before deploying, or handle that alert in Sigma + webhooks.
- If log bills jump unexpectedly → sample accepted VPC flow logs and drop health-check/debug logs at the shipper first.
- If unsure → grill the maintainer.
