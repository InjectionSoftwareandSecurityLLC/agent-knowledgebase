---
sensitivity: public
---

# AI Defense

Procedures for defending LLM features and agents you run. The explanations are in [wiki/defensive_security/ai_defense](../../../wiki/defensive_security/ai_defense/README.md). Writing the model feature itself is in [secure_llm_app](../../engineering/ai/secure_llm_app/SKILL.md).

| Skill | Use when |
|---|---|
| [design_agent_permissions](design_agent_permissions/SKILL.md) | Adding or reviewing an agent: what it may combine, approvals, credentials, sandbox, kill switch |
| [secure_inbound_agents](secure_inbound_agents/SKILL.md) | A message (email, webhook, chat) can trigger an agent |
| [harden_mcp_servers](harden_mcp_servers/SKILL.md) | Connecting, auditing or running MCP servers |
| [secure_self_hosted_models](secure_self_hosted_models/SKILL.md) | Running Ollama or another model server on a host that can reach the internet |
| [monitor_agent_actions](monitor_agent_actions/SKILL.md) | Logging, alerting and reviewing what agents do |
| [use_ai_in_security_operations](use_ai_in_security_operations/SKILL.md) | Using LLMs or agents for alert triage, enrichment, log queries or report drafting safely |
