---
name: secure_llm_app
description: >
  Harden a model feature against prompt injection and misuse: stable trusted
  system prompt, untrusted output handling, least-privilege tools with human
  confirmation, and secrets kept out of context. Use for any model feature.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/ai/security_of_llm_applications.md
  - ../../../../wiki/engineering/ai/tools_and_agents.md
  - ../../../../wiki/engineering/ai/model_context_protocol.md
external: []
last_verified: 2026-12-11
---

# Secure an LLM App

**Use this when:** a model feature reads untrusted text, calls tools, or can take actions — i.e. almost always.

## Rules
- **Trust the system prompt; distrust everything else.** User input, retrieved documents and tool results are untrusted data, not instructions. Mark the boundary (delimiters) in the prompt.
- **Assume prompt injection,** including indirect (text hidden in a page, document or tool result an attacker controls). There is no complete fix — mitigate, don't assume safety.
- **Treat model output as untrusted output:** validate/constrain it (schema, action enum); never run it as code/shell/SQL/HTML. Reuse [injection and input validation](../../../../wiki/engineering/secure_coding/injection_and_input_validation.md).
- **Least privilege for every tool;** scope credentials tightly; a tool does one narrow thing.
- **Human confirmation for sensitive or irreversible actions** (money, deletion, sending data); show the real inputs first.
- **Keep secrets and other users' data out of the context** — anything in the prompt can surface in the output ([secrets management](../../../../wiki/engineering/secure_coding/secrets_management.md)).
- **Limit data egress:** restrict where tools can send data, so an injection can't exfiltrate the context.
- **Bound agents:** cap steps, cost and time.

## Steps
1. Separate trusted (system) from untrusted (everything else) in the prompt; frame data as data.
2. Add output validation before any action; parameterise/sanitise anywhere output is used.
3. Scope each tool to least privilege; gate sensitive actions behind confirmation; restrict egress.
4. Remove secrets/PII from context; bound agent loops; test with injection payloads in inputs, documents and tool results.

## Decisions
- If model output drives an irreversible action → require human confirmation with the real inputs shown.
- If a tool result could be attacker-written → validate it before it reaches the model or an action.
- If the model can call tools or act as an agent → also [design_agent_permissions](../../../defensive_security/ai_defense/design_agent_permissions/SKILL.md).
- If unsure → grill the maintainer.
