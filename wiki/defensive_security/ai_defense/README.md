---
sensitivity: public
---

# AI Defense

How to defend the AI features and agents you run: what an agent should never combine, how to handle agents that act on outside messages, how MCP servers are attacked and contained, and why self-hosted model servers keep turning up on the open internet. The matching how-to skills are in [skills/defensive_security/ai_defense](../../../skills/defensive_security/ai_defense/README.md). Code-level prompt handling is in [engineering/ai](../../engineering/ai/security_of_llm_applications.md).

| Article | What it explains |
|---|---|
| [Threats to LLM Agents](llm_and_agent_threats.md) | The lethal trifecta, the Agents Rule of Two, excessive agency, and controls: budgets, bound approvals, credentials, egress, audit, kill switch |
| [Agents Triggered by Email, Webhooks and Chat](inbound_agent_defense.md) | What SPF, DKIM and DMARC do and do not prove, allowlists, treating messages as data, reply limits |
| [MCP Security for Operators](mcp_security.md) | Tool poisoning, rug pulls, confused deputies, over-scoped tokens, and pinning, sandboxing and logging |
| [Exposed Self-Hosted Model Servers](self_hosted_model_exposure.md) | How Ollama ends up public, what surveys found, binding to loopback, Docker ports, response |
| [AI in Security Operations](ai_in_security_operations.md) | Triage, query drafting and report writing guardrails, indirect prompt injection in logs, telemetry confidentiality and SIEM MCP servers |
