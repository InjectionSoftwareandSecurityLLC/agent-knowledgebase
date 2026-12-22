---
name: security_logging
description: >
  Decide what a multi-tenant service logs for security, how events are named
  and shaped, what never to log, and where logs go, how long they stay and
  how they are protected. Use when adding logging to a service or agent,
  before writing detections, or when preparing to investigate an incident.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/detection_and_monitoring/security_logging_and_monitoring.md
external:
  - path: ../../../engineering/infrastructure/add_observability/SKILL.md
    by: author
    summary: >
      General logging, metrics and alerting for a service. This skill adds only
      the security events and their protection.
---

# Security Logging

**Use this when:** a service, agent or host will hold customer data and you must be able to see and reconstruct an attack. Scope: a small multi-tenant SaaS; general logs and metrics are in [add_observability](../../../engineering/infrastructure/add_observability/SKILL.md).
## Rules
- One JSON object per line, never free text. Bound the length of every user-supplied value.
- Every event carries: timestamp (UTC, ISO 8601), service, tenant, actor, source address, event name, object, outcome and reason, request id.
- Use OWASP vocabulary names where one exists (`authn_login_fail`, `authz_fail`, `privilege_permissions_changed`, `sensitive_read`); write your own names down once and keep them stable.
- Log at least: logins (success and failure), MFA changes, password and token changes, authorization failures, tenant-boundary denials, role changes, admin and support access to customer data, exports, API key creation and use (key id, never the key), agent tool calls, logging turned off.
- Never log passwords, tokens, session ids, API keys, connection strings, encryption keys, full request bodies or whole customer records. Log ids and changed field names. Redact by key name in the logger and in error reporters.
- Do not exempt testers, monitors or "trusted" callers; flag them instead.
- Ship events off the host as they happen. The app's credential can append but not read or delete.
- Time sync (chrony or timesyncd) on every host, with a drift alert.
- Alert when logging stops: no events from a service for N minutes, or a monitor disabled.
- Logs are sensitive data: restrict who reads them and log that access.

## Steps
1. List events from the Rules and map each to an event name and the code location that emits it.
2. Add one logger function that builds the record, redacts, bounds and serialises; call it everywhere.
3. Turn on platform audit logs: cloud audit trail (with integrity validation), GitHub organization audit log export, Postgres `pgaudit` on the few sensitive tables, `auditd` watches on sudoers and SSH config, persistent journald.
4. Send all of it to one store the application cannot alter; add a read-only copy in write-once or versioned storage.
5. Set retention. Default: 90 days searchable, about a year archived; confirm against any contract or law.
6. Test: trigger each event once in a test tenant and find it in the store; send a value containing a newline and confirm it stays one entry; send a secret-named field and confirm it is redacted.
7. Add the silence alert and the first detections ([write_detections](../write_detections/SKILL.md)); send agent events here too ([monitor_agent_actions](../../ai_defense/monitor_agent_actions/SKILL.md)).

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Application security logger | Structured JSON logger (redacting secret keys & bounding strings) | Language loggers (`structlog`, `pino`, `slog`) | Free/OSS; emit one UTC ISO-8601 JSON line per event, never unstructured text |
| Log shipping & edge filtering | Vector | Fluent Bit (Apache-2.0, Kubernetes); Grafana Alloy | Vector is MPL-2.0; forwards to central store and write-once S3 archive |
| Linux host & syscall audit | `auditd` + `systemd-journald` | `auditd` + Laurel (enriched JSON) | Built into Linux; set `Storage=persistent`, lock audit rules (`-e 2`) |
| Postgres table auditing | `pgaudit` | Supabase Log Drains (hosted Pro/Team+) | Object-level auditing on high-value tables only (`auth.users`, tenants) |
| Host clock synchronization | `chrony` | `systemd-timesyncd` | Built-in Linux NTP clients; alert on clock drift across hosts |

## Decisions
- If a field might hold personal data or a secret → log an identifier or a hash, not the value.
- If you cannot keep logs off the host → treat the host's logs as untrusted after any compromise.
- If a platform keeps logs only briefly (hosted Postgres, GitHub) → export on a schedule.
- If storage cost bites → drop debug and info volume first, never authentication, authorization or admin events.
- If a law or contract sets retention → follow it and confirm with counsel.
- If unsure → grill the maintainer.
