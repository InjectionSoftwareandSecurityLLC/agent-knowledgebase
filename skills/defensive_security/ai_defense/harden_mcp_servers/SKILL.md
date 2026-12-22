---
name: harden_mcp_servers
description: >
  Connect and run MCP servers safely: pin reviewed tool definitions, scope
  per-server credentials, sandbox local servers, show real parameters on
  approval, log calls. Use when adding, auditing or operating MCP servers
  for an agent or coding assistant.
sensitivity: public
wiki:
  - ../../../../wiki/defensive_security/ai_defense/mcp_security.md
external:
  - path: ../../../engineering/ai/build_mcp_server/SKILL.md
    by: author
    summary: >
      Writing an MCP server; this skill covers operating and connecting them.
---

# Harden MCP Servers

**Use this when:** you connect third-party or self-built MCP servers to an agent, or review an existing setup. Scope: operators; for writing a server see [build_mcp_server](../../../engineering/ai/build_mcp_server/SKILL.md).
## Rules
- Each server is its own untrusted security domain. Never share tokens across servers.
- Install only from sources you verified; read the code and tool definitions; check the package name for typosquats.
- Pin a hash of each full tool definition (including schemas and annotations). A change blocks the server until re-reviewed.
- Per-server, narrowly scoped, short-lived credentials. Read-only enforced by a database role or API token, then tested.
- A server validates token audience and never forwards a client's token to another API.
- Local servers run sandboxed: minimal file system, no secrets beyond their own, no network unless needed. Local HTTP binds to localhost and checks Origin and Host.
- Tool annotations are hints, not enforcement. Tool output is untrusted data.
- Approvals show the full parameters, never a summary; no auto-approve with several servers connected.
- URL-fetching tools: validate every redirect hop and resolved IP; prefer an egress proxy.
- Log every call with parameters, user, tenant and time; redact secrets.

## Steps
1. Inventory servers: source, version, transport, credential, tools, which of [A]/[B]/[C] each adds ([design_agent_permissions](../design_agent_permissions/SKILL.md)).
2. Review each server's code and tool list; remove servers and tools the task does not need.
3. Store pins in version control; compare on every tool listing; treat mismatch as blocked.
4. Create a dedicated credential per server (scoped role, scoped OAuth). Test that writes fail where it should be read-only.
5. Run each local server in a container or equivalent sandbox; mount only what it needs.
6. Separate sensitive servers (payments, auth, PII) from general ones; do not connect both to one session without approval.
7. Turn on call logging and alerts for new tools, admin queries and unusual frequency ([monitor_agent_actions](../monitor_agent_actions/SKILL.md)).
8. Re-check on every server update and on a schedule; rescan dependencies.

## Tools

| Need | Default | Alternatives | Notes |
|---|---|---|---|
| Interactive tool & schema inspection | `@modelcontextprotocol/inspector` | Custom JSON-RPC check script | Official MCP project tool (MIT→Apache-2.0 transition); stores stdio/OAuth secrets in `~/.mcp-inspector/secrets.json` if no OS keychain exists |
| Static/protocol MCP security scan | `cisco-ai-defense/mcp-scanner` (local YARA/schema/protocol modes) | `snyk/agent-scan` (formerly `invariantlabs-ai/mcp-scan`) | `mcp-scanner` (Apache-2.0) runs locally without cloud keys; `agent-scan` (Apache-2.0) requires `SNYK_TOKEN` and sends configs to Snyk's API |

## Decisions
- If a server needs broad scopes "to work" → ask the maintainer or find a narrower server; do not grant them.
- If a client offers one-click install from a web page → refuse; installs come from reviewed config only.
- If the server proxies a third-party API → check confused-deputy conditions (static client id, consent) in the specification.
- If a pin mismatches → block, diff the definitions, re-review before re-pinning.
- If unsure → grill the maintainer.
