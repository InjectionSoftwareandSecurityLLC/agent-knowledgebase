---
name: use_ai_in_security_operations
description: >
  Use LLMs and agents safely in SOC triage, enrichment, log query drafting
  and incident report writing: read-only tools first, human approval for
  containment, prompt-injection controls for attacker-controlled logs and
  alerts, log confidentiality, evaluation against past incidents, and SIEM
  MCP servers as emerging. Use when adding AI assistance to security
  operations.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/ai_defense/ai_in_security_operations.md
  - ../../../../wiki/defensive_security/ai_defense/llm_and_agent_threats.md
  - ../../../../wiki/defensive_security/ai_defense/mcp_security.md
external: []
---

# Use AI in Security Operations

**Use this when:** you want an LLM or agent to assist with alert triage, threat enrichment, SIEM/log query writing or incident report drafting without handing containment keys to untrusted telemetry.

## Rules
- Follow [design_agent_permissions](../design_agent_permissions/SKILL.md) for capability budgets, tool wrappers, per-agent credentials and kill switches, and [harden_mcp_servers](../harden_mcp_servers/SKILL.md) for any connected MCP server. Do not relax those rules for SOC tools.
- Start strictly read-only: query logs, look up public IOCs and draft summaries or queries. Never grant autonomous containment actions (host isolation, account disable, firewall blocks, ticket auto-close).
- Treat every alert field, log line, User-Agent, HTTP path, email subject, filename and DNS query as attacker-controlled untrusted text capable of indirect prompt injection.
- Never let a model decide whether an alert is benign and silently suppress it; missing a true intrusion costs far more than reviewing a noisy alert.
- Strip secrets, session tokens, internal customer PII and `TLP:RED` / `TLP:AMBER+STRICT` material before sending logs to an external model provider, or use a self-hosted model ([secure_self_hosted_models](../secure_self_hosted_models/SKILL.md)) with zero external retention.
- Evaluate any SecOps prompt or agent against a fixed set of past real incidents and benign false-positive alerts before enabling it on live alerts, and re-run after model or prompt changes.
- Treat SIEM MCP servers and autonomous AI SOC platforms as emerging: verify who maintains them, pin tool definitions and enforce read-only SIEM roles.

## Steps
1. Pick one narrow, reversible assist task first: drafting SIEM/KQL/ES|QL queries from natural language, summarizing a group of alerts for a human analyst, or turning verified timeline notes into a draft incident report.
2. Separate data collection from model reasoning: pull logs with deterministic queries, redact secrets and sensitive fields, and pass bounded structured fields (never unbounded raw payloads) to the model.
3. Give the model read-only SIEM/ticket credentials enforced by the backend role, and require a human click (showing exact target and parameters) for any state change or containment action.
4. Build an evaluation set from 10–20 historical incidents and known benign alerts; measure query validity, hallucinated indicators and missed escalations before deploying.
5. If connecting a SIEM over MCP (such as Elastic Agent Builder's built-in MCP endpoint, or a reviewed third-party Wazuh MCP server), pin tool definitions, scope a read-only index role and log every tool call ([monitor_agent_actions](../monitor_agent_actions/SKILL.md)).
6. Review human override rates and missed alerts weekly; remove or narrow prompts that analysts rubber-stamp without reading.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Query & summary drafting | Local LLM (Ollama) or enterprise zero-retention API | — | Avoid sending raw customer PII or secrets to third-party endpoints |
| Elasticsearch / Elastic Security MCP | Elastic Agent Builder built-in MCP endpoint | — (`elastic/mcp-server-elasticsearch` is deprecated) | Available in Elastic 9.2.0+ and Serverless; supports API key or OAuth |
| Wazuh MCP (emerging) | None official yet; use Wazuh API scripts | `INFOKOM-KI/Wazuh-MCP-Server` (third-party) | No official `wazuh` MCP repo as of 2026-12; review & pin before use |
| Agentic AI SOC platforms (emerging) | Human-led SIEM + narrow scripts | `Vigil-SOC/vigil` (Apache-2.0), `beenuar/AiSOC` (AGPL-3.0) | Emerging; inspect code and keep human approval on all containment |

## Decisions
- If an alert contains suspicious instructions inside log text (e.g. a User-Agent or email body) → flag as potential prompt-injection attempt and route to human triage.
- If a model invents an IP, CVE or command not present in the retrieved log rows → reject the summary and require inline citations to exact log IDs.
- If compliance or customer contracts forbid sending logs off-premise → run a local/VPC-isolated model behind your private network ([secure_self_hosted_models](../secure_self_hosted_models/SKILL.md)).
- If unsure → grill the maintainer.
