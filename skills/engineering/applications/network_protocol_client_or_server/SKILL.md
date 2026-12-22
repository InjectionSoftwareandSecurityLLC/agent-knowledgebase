---
name: network_protocol_client_or_server
description: >
  Build a client or server that speaks a custom wire protocol over TCP:
  framing a byte stream into messages, text vs binary, handling partial reads,
  and versioning. Use when implementing a non-HTTP protocol, or deciding
  whether to design one at all.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/applications/network_protocols_and_custom_servers.md
external: []
---

# Build a Network Protocol Client or Server

**Use this when:** you're implementing a protocol over raw sockets, or weighing whether to invent one. Socket fundamentals: [TCP/IP and sockets](../../../../wiki/engineering/fundamentals/tcp_ip_and_sockets.md). Full reasoning: [network protocols and custom servers](../../../../wiki/engineering/applications/network_protocols_and_custom_servers.md).

## First: do you need a custom protocol?
Usually no. Check whether **HTTP/REST**, **gRPC**, **WebSocket** or **MQTT** fits first — you get libraries, tooling and interop for free, and you don't own the security surface. Go custom only for a real mismatch: extreme compactness, a hard real-time constraint, a legacy wire format, or a constrained embedded link.

## If you build one
- **Frame the stream.** TCP has no message boundaries, so define them: a **length prefix** (e.g. 4-byte big-endian length, then the bytes — the usual choice) or a **delimiter** (newline for text, with escaping). Write this into the spec first.
- **Handle partial reads.** A single read may return part of a message, one, or several. Buffer across reads and only dispatch a message once you have all of it. This is the #1 bug in hand-written protocols — test it with deliberately split input.
- **Fix byte order** in the spec (network protocols use big-endian) and pick text (debuggable with `nc`, larger) vs binary (compact, needs tooling) deliberately.
- **Pick the interaction pattern:** request/response (simplest), streaming/server-push (needs interleaving-friendly framing and an async or per-connection-concurrent server), or pub/sub.
- **Version from day one:** a version/capability handshake at connect, an extensible format (optional/reserved fields, not fixed offsets), and ignore unknown fields instead of erroring — old and new peers will coexist.

## Server concurrency
Serve many connections with the platform's concurrency model, not a thread-per-connection by reflex — see [concurrency models](../../../../wiki/engineering/fundamentals/concurrency_models.md) (goroutines in Go, async in Python). Set read/write timeouts and bound per-connection buffers so a slow or hostile peer can't hang or exhaust the server.

## Checklist
1. Confirmed a standard protocol genuinely doesn't fit?
2. Framing defined in the spec (length-prefix or delimiter)?
3. Reader buffers partial data and is tested with split/coalesced input?
4. Endianness fixed; text-vs-binary chosen on purpose?
5. Version/capability handshake and forward-compatible field handling?
6. Server bounds per-connection time and memory?

Treat all input off the wire as hostile — parsing and resource limits are a security surface (details belong in the security domain). If unsure whether to design a protocol, or about its shape → grill the maintainer.
