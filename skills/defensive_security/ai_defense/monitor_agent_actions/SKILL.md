---
name: monitor_agent_actions
description: >
  Log, alert on and review what AI agents do: structured tool-call logs the
  agent cannot edit, anomaly and cost alerts, approval-drift checks, review
  cadence. Use when an agent is going live, when auditing one, or when
  investigating suspected misuse.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/ai_defense/llm_and_agent_threats.md
  - ../../../../wiki/defensive_security/ai_defense/inbound_agent_defense.md
external: []
---

# Monitor Agent Actions

**Use this when:** an agent calls tools or acts on messages and you need to know afterwards, or while it runs, what it did and why. Scope: small SaaS; send these events to wherever [security_logging](../../detection_and_monitoring/security_logging/SKILL.md) puts the rest.
## Rules
- Log every decision and tool call: time, agent, session, tenant, user, tool, parameters (redacted), result status, approval id, policy version, cost.
- The log lives where the agent cannot write, edit or delete. If the agent can delete the record, there is no record.
- Redact secrets and personal data before logging; log identifiers, not full customer records.
- Log blocked and denied calls too, with the reason.
- A log nobody reviews is not oversight: name an owner, a cadence and the alert triggers.
- Cap spend, tokens, steps and calls per session and tenant; alert before the cap, block at it.
- New enforcement starts in log-only mode, then flips to blocking.

## Steps
1. Define the event schema once (JSON lines): `ts, agent, session, tenant, user, tool, params_redacted, outcome, approval_id, cost_usd`.
2. Write events from the tool wrapper (not from the model's own text), to an append-only sink: a separate database role with insert-only rights, or a log service.
3. Alert on: a tool never used before; calls per minute above baseline; repeated denials or approval failures; approvals used after expiry or reused; access to many tenants in one session; high-risk actions rising suddenly; spend near the cap; a cross-server flow (a credential or tenant id from one server appearing in a call to another); an inbound sender or volume spike.
4. Add canary data (a fake record or token no legitimate task touches); alert on any use ([deploy_canaries](../../detection_and_monitoring/deploy_canaries/SKILL.md)).
5. Review weekly at first: top tools, denials, approvals granted, anomalies; record that it was done.
6. Test the kill switch and an alert end to end each quarter.
7. On a suspected hijack: trigger the kill switch, revoke the agent's credentials, preserve the logs, then [respond_to_security_incident](../../incident_response/respond_to_security_incident/SKILL.md).

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Agent & LLM tracing | OpenTelemetry + `traceloop/openllmetry` | `langfuse/langfuse` (self-hosted), `Arize-ai/phoenix` | OpenLLMetry is Apache-2.0; Langfuse mixes MIT/`ee/` licenses; Phoenix is ELv2. Self-host to keep prompt/tool telemetry inside your network |
| Append-only audit sink | Postgres insert-only role | SIEM / log service ([security_logging](../../detection_and_monitoring/security_logging/SKILL.md)) | Enforced at DB/sink permissions so the agent cannot delete records |

## Decisions
- If the agent holds the log credentials → move logging to the wrapper with a separate credential first.
- If prompts or responses contain customer data → log hashes and ids by default, full text only under a retention limit and access control.
- If alert volume is high → tune thresholds on a baseline; do not mute the alert class.
- If a component's logs are from a vendor you do not control → treat them as claims; keep your own wrapper log.
- If unsure → grill the maintainer.
