---
title: Network Protocols and Custom Servers
summary: "Designing your own wire protocol and the server that speaks it: framing a byte stream into messages, text versus binary, request/response versus streaming, versioning, and why you reach for a custom protocol only after HTTP/gRPC/WebSocket don't fit."
sensitivity: public
skills:
  - ../../../skills/engineering/applications/network_protocol_client_or_server/SKILL.md
external: []
last_verified: 2026-12-11
---

# Network Protocols and Custom Servers

> **In short:** A network protocol is the agreement two programs use to talk over a socket. TCP gives you a reliable **byte stream with no message boundaries**, so a custom protocol's first job is **framing** — deciding where one message ends and the next begins (length prefix or delimiter). Then you choose text vs binary, request/response vs streaming, and a versioning scheme so old and new peers coexist. Reach for a custom protocol only when the standard ones (HTTP, gRPC, WebSocket, MQTT) genuinely don't fit; most of the time one of them does, and you get tooling and interop for free.

Before designing a protocol, read [TCP/IP and sockets](../fundamentals/tcp_ip_and_sockets.md) — this page builds directly on it.

## Framing: the problem TCP hands you

TCP delivers an ordered, reliable **stream of bytes**, not messages. A single `recv` may return half a message, one message, or several — the boundaries you sent are not preserved. So the protocol must impose them. Two standard approaches:

- **Length-prefix:** send the message length (say a 4-byte big-endian integer) then that many bytes. The reader reads the length, then reads exactly that many bytes. Simple, binary-friendly, the usual choice.
- **Delimiter:** end each message with a sentinel (a newline for text protocols). The reader accumulates until it sees the delimiter. Requires escaping the delimiter if it can appear in the payload.

<!-- check: run -->
```python
import struct
def frame(payload: bytes) -> bytes:
    return struct.pack(">I", len(payload)) + payload   # 4-byte length prefix
def read_one(buf: bytes):
    if len(buf) < 4: return None, buf                   # need the length first
    (n,) = struct.unpack(">I", buf[:4])
    if len(buf) < 4 + n: return None, buf               # whole body not here yet
    return buf[4:4+n], buf[4+n:]                         # message, remaining bytes
stream = frame(b"hello") + frame(b"world")[:3]          # 2nd message split mid-wire
msg, rest = read_one(stream)
print(msg, "| still buffering:", len(rest), "bytes")
```
<!-- check: output -->
```text
b'hello' | still buffering: 3 bytes
```

The reader must **buffer partial data across reads** and loop — this is the single most common bug in hand-written protocols. Byte order (endianness) must be fixed in the spec; network protocols conventionally use big-endian ([numbers in computers](../fundamentals/numbers_in_computers.md)).

### A receiver that survives any chunking

Real sockets hand you bytes in whatever sizes the network and the OS choose — never aligned to your messages. The correct receiver keeps a growing buffer, appends whatever each `recv` returns, and extracts *every* complete message it can before reading again. The loop below feeds the same byte stream in pathological chunk sizes (1 byte at a time, then a chunk carrying two-and-a-half messages) and recovers identical messages either way:

<!-- check: run -->
```python
import struct
def frame(p: bytes) -> bytes:
    return struct.pack(">I", len(p)) + p

class Receiver:
    """Accumulates bytes from arbitrary recv() chunks, yields whole messages."""
    def __init__(self): self.buf = bytearray()
    def feed(self, chunk: bytes):
        self.buf.extend(chunk)
        while len(self.buf) >= 4:                       # have a length?
            n = struct.unpack(">I", self.buf[:4])[0]
            if len(self.buf) < 4 + n:                   # whole body not yet here
                break
            yield bytes(self.buf[4:4+n])                # one complete message
            del self.buf[:4+n]                          # drop it, keep the rest

wire = frame(b"hello") + frame(b"world") + frame(b"!")
# Case A: one byte at a time (worst-case fragmentation)
a = Receiver(); got_a = [m for b in wire for m in a.feed(bytes([b]))]
# Case B: lumpy chunks that split messages mid-body
b = Receiver(); chunks = [wire[:6], wire[6:15], wire[15:]]
got_b = [m for c in chunks for m in b.feed(c)]
print(got_a); print(got_b); print("identical:", got_a == got_b)
```
<!-- check: output -->
```text
[b'hello', b'world', b'!']
[b'hello', b'world', b'!']
identical: True
```

Three rules make this robust: **never assume one `recv` is one message**; **extract in a `while`, not an `if`** (a single chunk can complete several messages); and **cap the declared length** (`n`) against a sane maximum before trusting it, or a hostile or corrupt peer can make you allocate gigabytes. On the write side, build the whole frame and write it in one call; on a non-blocking socket, be ready for a partial write and resend the remainder.

On a *blocking* connection the same read is shorter, because the standard library will loop for you: in Go, `io.ReadFull(conn, hdr[:4])` then `io.ReadFull(conn, body)` reads *exactly* those byte counts or returns an error — the explicit accumulator above is what you write when the socket is non-blocking or event-driven ([concurrency models](../fundamentals/concurrency_models.md)). Python's `recv(n)` has no such guarantee and may return fewer bytes, which is why the loop is mandatory there.

## Text vs binary

- **Text** (newline-delimited commands, JSON lines): human-readable, trivial to debug with `nc`/`telnet`, easy to extend; larger and slower to parse. Good for control protocols and low throughput. Parsing is a [parsers and compilers](../fundamentals/parsers_and_compilers.md) problem; watch [Unicode](../data/unicode_and_text.md) if it's UTF-8.
- **Binary** (length-prefixed structs, Protocol Buffers, MessagePack): compact and fast; needs tooling to inspect. Good for high throughput and constrained links. See [serialization formats](../data/serialization_formats.md).

## Interaction patterns

- **Request/response:** client sends, waits for one reply (like HTTP). Simplest to reason about.
- **Streaming / server-push:** either side sends messages at will (chat, telemetry, games). Needs framing that supports interleaving and often an async or multi-connection server ([concurrency models](../fundamentals/concurrency_models.md)).
- **Pub/sub:** a broker fans messages out to subscribers (MQTT, NATS).

## Versioning and compatibility

Peers upgrade at different times, so design for mismatch from day one: put a version or capability handshake at connection start, make the format extensible (self-describing fields, reserved/optional fields rather than fixed offsets you can never change), and ignore unknown fields rather than erroring. This is the same discipline as schema evolution in [serialization formats](../data/serialization_formats.md).

## Prefer a standard protocol

A custom protocol means you also own its security, tooling, libraries and documentation. Before writing one, check whether **HTTP/REST** (ubiquitous tooling), **gRPC** (typed RPC with codegen, streaming), **WebSocket** (bidirectional over HTTP infra), or **MQTT** (pub/sub for IoT) already fits. Choose custom only for a genuine mismatch — extreme compactness, a hard real-time constraint, an existing legacy wire format, or a constrained embedded link ([embedded and microcontrollers](embedded_and_microcontrollers.md)). When you do, see [build a network protocol client or server](../../../skills/engineering/applications/network_protocol_client_or_server/SKILL.md).
