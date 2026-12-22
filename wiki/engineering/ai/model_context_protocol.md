---
title: The Model Context Protocol
summary: "What MCP is, how hosts, clients and servers fit together, the tools, resources and prompts a server offers, the stdio and HTTP transports, and the security duties that follow."
sensitivity: public
skills:
  - ../../../skills/engineering/ai/build_mcp_server/SKILL.md
  - ../../../skills/engineering/ai/secure_llm_app/SKILL.md
external: []
last_verified: 2026-12-11
---

# The Model Context Protocol

> **In short:** The Model Context Protocol (MCP) is an open JSON-RPC protocol that lets an AI application discover and use tools, data and prompts offered by separate servers. A server describes what it offers; the application decides what the model may see and call. Build servers with the official SDK, keep their tools narrow, and treat everything a server says as untrusted input.

The protocol is versioned by date and has changed substantially in 2026. This page describes the specification version dated 2026-07-28, which the project's site served as the latest when this page was written.[^spec] If you meet older tutorials, check what they describe: earlier revisions had a connection handshake and sessions that this one removes.[^changes]

## The problem it solves

Without a standard, each AI application needs its own custom code for each tool or data source. MCP is modelled on the Language Server Protocol, which did the same job for programming-language support in editors, and standardises how an application integrates extra context and tools.[^spec] A server written once should work in any application that speaks the protocol.

## Roles

The protocol names three parties:[^spec]

- **Hosts** are the LLM applications that start connections (an IDE, a chat client, an agent runner).
- **Clients** are connectors inside the host. The architecture page says a host creates and manages several clients, each with a one-to-one relationship with a particular server.[^arch]
- **Servers** provide context and capabilities.

The host is where policy lives. It decides which servers to connect to, shows consent prompts, and enforces security boundaries between servers.[^arch]

## What a server offers

Servers can offer three kinds of feature:[^spec]

| Feature | What it is | Who decides to use it |
|---|---|---|
| Tools | Functions for the model to execute | The model, with the host gating it |
| Resources | Context and data, for the user or the model to use | Application or user |
| Prompts | Templated messages and workflows | The user |

Tools are the part most builders meet first. They are "model-controlled": the language model can discover and invoke them from context. The specification still says that there SHOULD always be a human in the loop able to deny tool invocations, and that applications should show which tools are exposed and confirm operations.[^tools] A tool has a name, a description and a JSON Schema for its input, and calls go through `tools/list` and `tools/call`.[^tools]

## What the messages look like

A tool call and its result are ordinary JSON-RPC. From the specification's examples, a call is a `tools/call` request with the tool's `name` and `arguments`, and the result carries a list of `content` blocks and an `isError` flag.[^tools]

There are two kinds of failure, and the split is the most useful design lesson in the tools page. **Protocol errors** (an unknown tool, a malformed request) come back as JSON-RPC errors, and the specification says models are less likely to fix them. **Tool execution errors** (an API failure, a bad date, a business rule) come back as a normal result with `isError: true` and a message the model can act on, and clients SHOULD pass these to the model so it can retry with corrected arguments.[^tools]

This program is a small dispatcher that shows the two paths. It is not a server (no transport, no capability negotiation); use the SDK for that.

<!-- check: run -->
```python
import json

TOOLS = {
    "add": {
        "description": "Add two integers.",
        "inputSchema": {"type": "object",
                        "properties": {"a": {"type": "integer"}, "b": {"type": "integer"}},
                        "required": ["a", "b"]},
        "fn": lambda a, b: a + b,
    }
}


def handle(request):
    """Dispatch one JSON-RPC request for the tools feature. Not a full MCP server."""
    method, params, rid = request["method"], request.get("params", {}), request["id"]
    if method == "tools/list":
        listed = [{"name": n, "description": t["description"], "inputSchema": t["inputSchema"]}
                  for n, t in sorted(TOOLS.items())]  # deterministic order
        return {"jsonrpc": "2.0", "id": rid, "result": {"resultType": "complete", "tools": listed}}
    if method == "tools/call":
        tool = TOOLS.get(params.get("name"))
        if tool is None:  # protocol error: the request itself is wrong
            return {"jsonrpc": "2.0", "id": rid,
                    "error": {"code": -32602, "message": f"Unknown tool: {params.get('name')}"}}
        args = params.get("arguments", {})
        missing = [k for k in tool["inputSchema"]["required"] if k not in args]
        if missing or not all(isinstance(args[k], int) for k in args):
            text = f"Invalid arguments: need integers {tool['inputSchema']['required']}"
            return {"jsonrpc": "2.0", "id": rid, "result": {
                "resultType": "complete", "isError": True,
                "content": [{"type": "text", "text": text}]}}  # execution error: the model can retry
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "resultType": "complete", "isError": False,
            "content": [{"type": "text", "text": str(tool["fn"](**args))}]}}
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "Method not found"}}


for req in (
    {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "add", "arguments": {"a": 1, "b": 2}}},
    {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "add", "arguments": {"a": 1}}},
    {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "sub", "arguments": {}}},
):
    print(json.dumps(handle(req)))
```

<!-- check: output -->
```text
{"jsonrpc": "2.0", "id": 1, "result": {"resultType": "complete", "isError": false, "content": [{"type": "text", "text": "3"}]}}
{"jsonrpc": "2.0", "id": 2, "result": {"resultType": "complete", "isError": true, "content": [{"type": "text", "text": "Invalid arguments: need integers ['a', 'b']"}]}}
{"jsonrpc": "2.0", "id": 3, "error": {"code": -32602, "message": "Unknown tool: sub"}}
```

The `resultType` field and the `-32602` code for an unknown tool follow the 2026-07-28 examples.[^tools] A real request also carries its protocol version and client capabilities in `_meta`, which the next section explains.[^changes]

## What changed in 2026-07-28

The specification's own change list for this version is worth knowing, because most older material predates it:[^changes]

- **Stateless.** The `initialize` handshake is removed. Every request carries its protocol version and client capabilities in `_meta`.
- **No protocol-level sessions.** The `Mcp-Session-Id` header is gone, and list endpoints no longer vary per connection. A server needing state across calls hands out explicit handles that travel as ordinary tool arguments.
- **`server/discover`.** Servers must implement it to advertise their versions, capabilities and identity.
- **Server-initiated requests replaced** by a multi round-trip pattern: a server returns an interim `input_required` result and the client retries with the answers.
- **Roots, Sampling and Logging are deprecated.** They still work, but new implementations should not add them.
- **Tasks** (long-running operations) moved out of the core into an extension.
- **Caching hints** (`ttlMs`, `cacheScope`) on list results, and tools should be returned in a deterministic order, which helps both client caches and LLM prompt-cache hits.

## Transports

Protocol meaning is identical on every transport; a transport only frames and delivers messages.[^transports] The standard two:

- **stdio.** The client launches the server as a subprocess and exchanges newline-delimited JSON-RPC over stdin and stdout. The server MUST NOT write anything to stdout that is not a valid MCP message; logging goes to stderr.[^stdio] The commonest beginner bug is a stray `print` that corrupts the stream.
- **Streamable HTTP.** Each message is an HTTP POST to a single endpoint, and replies arrive as a JSON object or a request-scoped event stream.[^transports] Servers MUST validate the `Origin` header to prevent DNS rebinding, and SHOULD bind only to localhost when running locally.[^http]

The older HTTP+SSE transport is classed as deprecated; do not adopt it for new work.[^changes]

## Authorization

A remote server that holds user data needs authentication. The specification models a protected MCP server as an OAuth 2.1 resource server, and requires clients to implement Resource Indicators (RFC 8707) so a token names the server it is for.[^auth] For the general mechanics of tokens and OAuth see [Sessions, Tokens and OAuth](../backend/sessions_tokens_and_oauth.md). A local stdio server is a subprocess the client launches,[^stdio] so it runs with whatever permissions that process has; that is a reason to give it narrow ability.

## Security duties

The specification is blunt that MCP "enables powerful capabilities through arbitrary data access and code execution paths", and that "Tools represent arbitrary code execution and must be treated with appropriate caution." It adds that descriptions of tool behaviour, such as annotations, are untrusted unless obtained from a trusted server.[^spec]

For servers, the specification says MUST validate all tool inputs, implement proper access controls, rate limit invocations and sanitize outputs. For clients it says SHOULD prompt for confirmation on sensitive operations, show tool inputs to the user before calling the server (to avoid accidental or malicious exfiltration), and validate results before passing them to the model.[^tools] These duties are the same ones in [Security of LLM Applications](security_of_llm_applications.md): a tool result is data an attacker may have written, so connecting a third-party server widens what can influence your model.

## Building and consuming servers

Write servers with an official SDK, which derives the schema from type hints and handles the protocol. The Python SDK's README shows a server as a few lines, a decorated function becoming a tool:[^sdk]

<!-- check: skip: needs the mcp package installed -->
```python
from mcp.server import MCPServer

mcp = MCPServer("Demo")


@mcp.tool()
def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b
```

Design rules that follow from the above: give each tool one clear job and a precise description; validate input again in code; return actionable errors with `isError`; never print to stdout on stdio; request least privilege; and test the server with the SDK's inspector or a client before connecting a model. SDK APIs are young and their names have changed between releases, so check the README of the version you install.

**Defending it in operation:** [MCP Security for Operators](../../defensive_security/ai_defense/mcp_security.md) (Defensive Security).

## References

[^spec]: Model Context Protocol, *Specification*, version 2026-07-28, sections Overview and Security and Trust & Safety. https://modelcontextprotocol.io/specification/latest (accessed 2026-12-11).
[^changes]: Model Context Protocol, *Key Changes*, version 2026-07-28. https://modelcontextprotocol.io/specification/2026-07-28/changelog (accessed 2026-12-11).
[^arch]: Model Context Protocol, *Architecture*, version 2026-07-28. https://modelcontextprotocol.io/specification/2026-07-28/architecture (accessed 2026-12-11).
[^tools]: Model Context Protocol, *Tools*, version 2026-07-28, sections User Interaction Model, Protocol Messages, Error Handling and Security Considerations. https://modelcontextprotocol.io/specification/2026-07-28/server/tools (accessed 2026-12-11).
[^transports]: Model Context Protocol, *Transports*, version 2026-07-28. https://modelcontextprotocol.io/specification/2026-07-28/basic/transports (accessed 2026-12-11).
[^stdio]: Model Context Protocol, *stdio*, version 2026-07-28. https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/stdio (accessed 2026-12-11).
[^http]: Model Context Protocol, *Streamable HTTP*, version 2026-07-28. https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http (accessed 2026-12-11).
[^auth]: Model Context Protocol, *Authorization*, version 2026-07-28. https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization (accessed 2026-12-11).
[^sdk]: Model Context Protocol project, *MCP Python SDK*, README. https://github.com/modelcontextprotocol/python-sdk (accessed 2026-12-11).
