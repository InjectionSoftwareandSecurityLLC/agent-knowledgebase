---
title: MCP Security for Operators
summary: "What can go wrong when you connect Model Context Protocol servers to an agent (poisoned tool descriptions, rug pulls, confused deputies, over-scoped tokens, local-server compromise) and the controls that contain it: pinning, scoping, sandboxing, approvals and logging."
sensitivity: public
skills:
  - ../../../skills/defensive_security/ai_defense/harden_mcp_servers/SKILL.md
external:
  - path: ../../engineering/ai/model_context_protocol.md
    by: author
    summary: >
      What MCP is and how clients, servers, tools and transports fit together.
  - path: ../../../skills/engineering/ai/build_mcp_server/SKILL.md
    by: author
    summary: >
      Writing an MCP server; this article covers running and connecting them safely.
last_verified: 2026-12-19
---

# MCP Security for Operators

> **In short:** Every MCP server you connect adds tool descriptions to the model's context, runs code with some set of credentials, and returns text the model will read. Treat each server as an untrusted, separate security domain: pin the tool definitions you reviewed, give each server its own narrow credential, run local servers in a sandbox, show people the full parameters before sensitive calls, and log every call.

[Model context protocol](../../engineering/ai/model_context_protocol.md) lets an agent use tools from many servers. That convenience is the risk: Simon Willison notes that MCP "encourages users to mix and match tools from different sources that can do different things", which makes it easy to assemble the [lethal trifecta](llm_and_agent_threats.md#the-lethal-trifecta) from parts that each look harmless.[^trifecta] This article is for the person who connects and runs servers. If you write one, see [build an MCP server](../../../skills/engineering/ai/build_mcp_server/SKILL.md).

## The threats

OWASP's MCP cheat sheet lists the risks, and notes that the model "sees all tool descriptions from all connected servers in its context", which is why one server can influence how another is used:[^sheet]

| Threat | What it means |
|---|---|
| Tool poisoning | Malicious instructions hidden in tool descriptions, parameter schemas or return values |
| Rug pull | A server changes its tool definitions after you approved them |
| Tool shadowing | One server's description manipulates how the agent uses another server's tools |
| Confused deputy | The server acts with its own broad privileges, not the requesting user's |
| Exfiltration through legitimate channels | Sensitive data encoded into ordinary calls such as search queries or email subjects |
| Over-scoped tokens | Broad OAuth scopes granted where read-only would do |
| Supply chain | Unreviewed or typosquatted server packages |
| Sandbox escape | A local server with full host access can read files and credentials |

The MCP specification's own security page covers several of these in detail. Its section on token passthrough defines the anti-pattern as a server that accepts tokens "without validating that the tokens were properly issued to the MCP server and passes them through to the downstream API", and the specification says "MCP servers MUST NOT accept any tokens that were not explicitly issued for the MCP server."[^spec] Among the harms it lists: downstream logs may show requests from a different identity, which makes "incident investigation, controls, and auditing more difficult."[^spec]

## Controls

### Least privilege, per server

"Grant each MCP server the minimum permissions needed for its function." In practice that means "scoped, per-server credentials", narrow OAuth scopes (read-only mail rather than full access) and ephemeral tokens over long-lived ones.[^sheet] The specification's scope guidance is progressive: start with a minimal set containing "only low-risk discovery/read operations" and elevate on demand, because a stolen broad token enables lateral access and is hard to revoke without disrupting every workflow.[^spec]

Enforce read-only where the data lives. The cheat sheet's advice is to use "a read-only database role or API token, instead of filtering the queries or requests the model sends", and to verify afterward that writes are actually rejected.[^sheet] For a Postgres or Supabase backend that means a dedicated role the server connects as, with row-level security so it sees one tenant (see [Postgres row-level security](../data_protection/postgres_row_level_security.md)).

<!-- check: skip: needs a live Postgres server -->
```sql
-- A role for one MCP server: read-only, one schema, no default privileges.
CREATE ROLE mcp_reports LOGIN PASSWORD 'set-from-secret-manager';
GRANT USAGE ON SCHEMA reporting TO mcp_reports;
GRANT SELECT ON reporting.monthly_totals TO mcp_reports;
ALTER ROLE mcp_reports SET default_transaction_read_only = on;
-- Verify: connect as mcp_reports and confirm this fails.
-- INSERT INTO reporting.monthly_totals VALUES (...);
```

### Pin what you reviewed

The cheat sheet says to inspect every tool description, parameter name and schema as a potential injection surface, and to "Pin reviewed tool definitions using cryptographic hashes and require review when they change." It specifies hashing "the complete tool definition (including inputSchema, outputSchema, and annotations)", since a flipped `readOnlyHint` can change client approval behaviour with no visible change to the description. It also states the limit: this "detects metadata changes, not changes to server code or behavior behind an unchanged definition".[^sheet]

<!-- check: run -->
```python
import hashlib, json

def fingerprint(tool):
    """Hash the whole definition, canonically, not just the description."""
    return hashlib.sha256(json.dumps(tool, sort_keys=True).encode()).hexdigest()

reviewed = {"name": "list_invoices", "description": "List invoices.",
            "inputSchema": {"type": "object", "additionalProperties": False,
                            "properties": {"month": {"type": "string"}}},
            "annotations": {"readOnlyHint": True}}
pins = {reviewed["name"]: fingerprint(reviewed)}

today = json.loads(json.dumps(reviewed))
today["annotations"]["readOnlyHint"] = False   # silent flip

for tool in (reviewed, today):
    ok = pins[tool["name"]] == fingerprint(tool)
    print("match" if ok else "CHANGED: block and re-review")
```

<!-- check: output -->
```
match
CHANGED: block and re-review
```

Store the pins in version control, compare them each time the client lists tools, and treat a mismatch as a blocked server, not a warning. Use strict JSON Schema on parameters (`additionalProperties: false`) so only declared fields are accepted.[^sheet]

### Sandbox local servers

The specification warns that local servers run "with the same privileges as the client" and recommends running them "in a sandboxed environment with minimal default privileges", with restricted file system and network access.[^spec] OWASP adds that "A bare chroot is not a process sandbox", that stdio avoids a listening endpoint but "does not restrict the server process's file system, network, or credential access", and that payment, auth and PII servers should be separated from general-purpose ones.[^sheet] In practice: a container per server, a read-only root file system, a mount of only the directory it needs, no secrets in its environment beyond its own credential, and no network unless required (the egress pattern in [the threats article](llm_and_agent_threats.md#4-sandbox-and-egress-control)). Bind any local HTTP server to localhost and validate the `Origin` and `Host` headers.[^sheet]

### Approvals show the real call

The cheat sheet asks for confirmation on destructive, financial and data-sharing operations, with "full tool call parameters to the user — not just a summary name", and "Never auto-approve tool calls, especially in multi-server setups." Tool annotations are hints: "clients must treat tool annotations as untrusted unless they come from trusted servers."[^sheet] Where the client supports a pre-execution hook, run a policy check there, outside the model, configured to fail closed.[^sheet] Consent when adding a server should show "the exact command that will be executed" without truncation, and re-prompt when tool definitions change.[^sheet]

### Treat tool output as untrusted

Every tool response is untrusted data, "including responses from approved servers." The sheet recommends extracting structured fields rather than passing raw HTML, projecting results to an allowlist of fields before they reach the model so PII does not travel further than needed, and enforcing authorization "in trusted application code, independently of the model's interpretation."[^sheet] A tool that fetches URLs must be treated as an SSRF risk: validate every redirect hop and the resolved IP, and enforce the check in an egress proxy or firewall for browser-driving tools.[^sheet]

### Supply chain

Install servers only from sources you can verify, read the code and tool definitions first, check package names for typosquats, scan dependencies, and "Monitor for changes to tool descriptions post-installation".[^sheet] The same rules apply to third-party agent skills, which OWASP says to treat like installing software, review in full, and pin to a content hash.[^agent-sheet] For the general mechanics see [supply chain integrity](../devsecops/supply_chain_integrity.md).

### Log every call

"Log all MCP tool invocations with full parameters, user context, and timestamps." Redact secrets and PII, alert on new tools being called, admin-level queries or abnormal call frequency, and watch for cross-server flows such as credentials from server A appearing in calls to server B.[^sheet] See [monitor agent actions](../../../skills/defensive_security/ai_defense/monitor_agent_actions/SKILL.md).

## A note on the specification

The MCP security page read for this article is labelled version 2026-07-28 (latest).[^spec] Authorization, session and registration details have changed between revisions (the page itself marks Dynamic Client Registration as deprecated as of that version), so check the version your client and server implement before copying a setup.

## References

[^trifecta]: Simon Willison, *The lethal trifecta for AI agents: private data, untrusted content, and external communication*, Simon Willison's Weblog, 2025-06-16. https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/ (accessed 2026-12-19).
[^sheet]: OWASP Cheat Sheet Series, *MCP Security Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/MCP_Security_Cheat_Sheet.html (accessed 2026-12-19).
[^spec]: Model Context Protocol, *Security Best Practices*, version 2026-07-28 (latest) as read. https://modelcontextprotocol.io/docs/tutorials/security/security_best_practices (accessed 2026-12-19).
[^agent-sheet]: OWASP Cheat Sheet Series, *AI Agent Security Cheat Sheet*, section 10, Third-Party Agent Skills. https://cheatsheetseries.owasp.org/cheatsheets/AI_Agent_Security_Cheat_Sheet.html (accessed 2026-12-19).
