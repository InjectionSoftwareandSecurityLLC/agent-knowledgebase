---
name: design_agent_permissions
description: >
  Decide what an AI agent may combine, do unsupervised, hold and reach:
  capability budget per session, approvals, per-agent credentials, sandbox
  and egress, kill switch. Use when adding or reviewing any agent that has
  tools, reads outside text, or touches customer data.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/ai_defense/llm_and_agent_threats.md
external:
  - path: ../../../engineering/ai/secure_llm_app/SKILL.md
    by: author
    summary: >
      Code-level prompt handling and output validation for a model feature;
      this skill covers the architecture around it.
---

# Design Agent Permissions

**Use this when:** an agent can call tools, read text an outsider can write, or reach data of more than one tenant. Scope: agents you run in a small multi-tenant SaaS; larger setups add policy services.
Prompt handling and output validation are in [secure_llm_app](../../../engineering/ai/secure_llm_app/SKILL.md). Do that too; it is not enough alone.

## Rules
- Never let one session combine untrusted input, sensitive data or systems, and the ability to change state or communicate out ([A], [B], [C]). Allow two. All three means a human approves each consequential action, at minimum.
- Authorization lives in code outside the model. The model proposes; a wrapper checks and executes.
- No wildcard tools: no "run any shell command", no "fetch any URL". Write narrow tools.
- Each agent gets its own credential, scoped to one tenant where tenants differ, read-only where it only reads, short-lived where possible. Read-only is enforced at the data source (a database role), not by filtering queries.
- The agent cannot edit its own permissions, allowlists, hooks, logs or approvals. Config that widens access is writable only by an admin.
- Approvals are bound to the exact call (actor, tool, target, parameters, expiry), single use, and fail closed.
- Cap steps, tokens, time and spend per session and per tenant.
- Every agent has a kill switch that blocks outbound and state-changing tools at once.

## Steps
1. List each agent and every tool. Tag each tool [A], [B] and/or [C]. Remove tools the task does not need.
2. For any session with all three tags, split it (triage session with no data access, action session with no raw inbox) or require approval per action. Pass only structured fields between sessions, never copied free text.
3. Classify actions: low (read own tenant data) runs; medium and high (write, send, delete, spend, share data) need approval or a policy check; unknown tools default to high.
4. Put a wrapper around every tool call that checks tenant, scope and approval, then logs the decision ([monitor_agent_actions](../monitor_agent_actions/SKILL.md)).
5. Issue per-agent credentials; store them in a secrets manager, never in the prompt or the agent's writable config.
6. Sandbox the agent (container, read-only file system, no secrets beyond its own credential); give it no network, or only an allowlisting proxy for named hosts.
7. Add the kill switch (one flag outside the agent's reach, checked per call) and revoke-credentials step; test it once.
8. Write abuse-case tests (tool misuse, approval reuse, cross-tenant read, cost loop) and run them when prompts, tools or policies change.

## Decisions
- If the task truly needs [A]+[B]+[C] in one session → human approval on every consequential action, no autonomous mode.
- If the agent reads email, webhooks or chat → also [secure_inbound_agents](../secure_inbound_agents/SKILL.md).
- If it uses MCP servers → also [harden_mcp_servers](../harden_mcp_servers/SKILL.md).
- If a guardrail or filter is proposed as the control → add it as an alert layer, keep the architectural control.
- If a tool is a coding agent's shell → pre-execution hook that fails closed, plus a sandbox; approval prompts alone become habit.
- If unsure → grill the maintainer.
