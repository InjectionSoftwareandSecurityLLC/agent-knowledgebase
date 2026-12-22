---
name: deploy_canaries
description: >
  Plant honeytokens and canary tokens (cloud keys, documents, database dumps,
  a fake tenant, MCP configs) so any touch raises a high-confidence alert. Use
  when setting up early breach detection, after a leak or intrusion, or when
  adding agents that read credentials and files.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/detection_and_monitoring/deception_and_canaries.md
external: []
---

# Deploy Canaries

**Use this when:** you want an alarm that needs no tuning because nothing legitimate touches the decoy. Scope: small team; hosted Canarytokens (thinkst) or the same idea built in your app.
## Rules
- A canary holds nothing real: no real data and no working secret.
- One token per location, with a self-describing memo (where it is, what it imitates).
- Alerts go to the same pager path as high-severity detections, by webhook or email to a watched address.
- Keep a register (location, type, date planted, last tested) outside the place being watched.
- Your own tooling must not touch canaries: backup jobs, secret scanners, indexers and coding agents read files. Test each one before trusting silence.
- Never put an MCP-configuration token where your own coding tools load config.

## Steps
1. Choose placements, one per layer:
   - AWS-key token in a private repo and in `~/.aws/credentials` on the agent host (alerts can lag 2 to 30 minutes).
   - Document token (Word, Excel, PDF) on a shared drive with a tempting name.
   - Unique-email token as the contact address of a fake tenant or user row.
   - MySQL-dump token beside real backups, only if you run MySQL; kubeconfig token only if you run Kubernetes.
   - MCP-config token in a decoy repo or an unread directory.
2. For the fake tenant: insert a tenant with an `is_canary` flag and believable fake rows; exclude it from billing, analytics, counts and admin lists; make row-level security hide it from every user.
3. In the application, check every tenant id that enters the system (requests, exports, agent tool calls) against the canary list and emit a `critical` `canary_touched` event.
4. Create each token with the alert target and memo; plant it.
5. Trigger each once on purpose and confirm the alert reaches a person.
6. Record it in the register; retest every quarter and after any move.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Hosted tripwire tokens (keys, docs, URLs, MCP) | Canarytokens (`canarytokens.org`) | Self-hosted `canarytokens-docker`; app-side `is_canary` tenant checks | Hosted service is free, alerts phone home to Thinkst; self-host if external webhooks are disallowed |
| Network service honeypot decoys | OpenCanary (`thinkst/opencanary`) | Custom decoy routes inside your app | BSD-3-Clause (Python); low resource footprint; Linux `portscan` module disabled in Docker |
| Managed deception appliances | OpenCanary + Canarytokens (OSS) | Thinkst Canary (commercial hardware/virtual appliances) | Thinkst Canary is paid SaaS/hardware with managed console and syslog/webhook integrations |

## Decisions
- If a canary fires → treat it as an intrusion until shown otherwise; follow [respond_to_security_incident](../../incident_response/respond_to_security_incident/SKILL.md).
- If you cannot send token alerts to a third-party service → build the application-side canaries only, or self-host after reading the project's own instructions.
- If your own tool trips a canary → move the canary, do not suppress the alert.
- If a canary has not been tested for a year → retest before relying on it.
- If unsure → grill the maintainer.
