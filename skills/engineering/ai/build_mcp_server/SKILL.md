---
name: build_mcp_server
description: >
  Expose tools, resources or prompts to a model over the Model Context Protocol
  safely: validate every input, scope access, rate-limit, and sanitize outputs.
  Use when building an MCP server or client integration.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/ai/model_context_protocol.md
external: []
last_verified: 2026-12-11
---

# Build an MCP Server

**Use this when:** exposing tools/resources/prompts to a model via MCP, or integrating a third-party MCP server as a client.

## Rules (server)
- **Validate all tool inputs** against a declared schema; reject anything malformed before acting.
- **Implement proper access controls and scope each tool narrowly** — the least capability that works, not "run arbitrary X".
- **Rate-limit tool invocations** and bound anything expensive or destructive.
- **Sanitize outputs** before returning them; a tool result becomes data the model treats as input.
- **Scope credentials** to exactly what each tool needs; keep secrets out of tool descriptions and results.

## Rules (client)
- **Prompt for user confirmation on sensitive operations** before invoking them.
- **Show tool inputs to the user before calling** the server, to avoid accidental or malicious exfiltration.
- **Validate results before passing them to the model** — a third-party server's output is untrusted and may carry injected instructions.
- **Trust the connection, not the content:** connecting a server widens what can influence your model ([security of LLM applications](../../../../wiki/engineering/ai/security_of_llm_applications.md)).

## Steps
1. Define each tool's schema (inputs, output shape) and its least-privilege scope.
2. Implement with input validation, access control, rate limiting and output sanitisation.
3. As a client, add confirmation + input display for sensitive ops and validate server results.
4. Test with malformed and hostile inputs, not just valid ones.

## Decisions
- If a tool would need broad credentials → split it into narrower tools, or don't expose it.
- If a server's output flows to an action → validate it as untrusted input first.
- If the server will run in production or touch sensitive data → also [harden_mcp_servers](../../../defensive_security/ai_defense/harden_mcp_servers/SKILL.md).
- If unsure → grill the maintainer.
