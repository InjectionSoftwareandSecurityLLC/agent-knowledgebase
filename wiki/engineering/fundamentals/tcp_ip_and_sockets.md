---
title: TCP/IP and Sockets
summary: "The layered model under every network program, what TCP guarantees (a reliable, in-order byte stream) and what it does not (message boundaries), UDP as the alternative, and the socket API traps that bite — partial reads, Nagle, and TIME_WAIT."
sensitivity: public
skills: []
external: []
last_verified: 2026-12-11
---

# TCP/IP and Sockets

> **In short:** IP moves packets between hosts, unreliably. TCP builds on it "a reliable, in-order, byte-stream service": bytes arrive, in order, exactly once, or the connection fails — but it is a *stream*, not messages, so one `send` is not one `recv` and you must frame your own messages. UDP skips all of that for speed and keeps datagram boundaries. At the socket API, the traps are treating a read as a whole message, forgetting that writes can be partial, and misreading connection-teardown states like `TIME_WAIT`.

Almost every program that talks to another machine does it over TCP/IP, usually through the socket API. Understanding the few guarantees it makes — and the ones it doesn't — prevents a whole class of bugs.

## The layers

Networking is built in layers, each using the one below:

| Layer | Does | Example |
|---|---|---|
| Link | Moves frames on one physical network | Ethernet, Wi-Fi |
| Internet (IP) | Routes packets between hosts, host to host | IPv4, IPv6 |
| Transport | End-to-end delivery between programs (ports) | TCP, UDP |
| Application | What the bytes mean | HTTP, DNS, SMTP |

IP alone is best-effort: packets may be dropped, duplicated or reordered. The transport layer decides what to do about that.

## What TCP guarantees

TCP "provides a reliable, in-order, byte-stream service to applications".[^tcp] Unpacked: every byte you send arrives, exactly once, in the order you sent it — or, if the network makes that impossible, the connection is reported as failed. A connection is established with the **three-way handshake**, "the procedure used to establish a connection",[^handshake] whose purpose is "to prevent old duplicate connection initiations from causing confusion".[^handshake2]

The guarantee people forget is the word **stream**. TCP does not preserve message boundaries. If you `send` 100 bytes and then 50 bytes, the other end may `recv` 150 at once, or 80 then 70, or any other split. So:

- **You must frame your own messages** — a length prefix, or a delimiter — and loop reading until you have a whole one. *One read equals one message* is a bug waiting for a slow network.
- **Writes can be partial too.** A `write`/`send` may accept fewer bytes than offered; loop until all are written.

## UDP: the other choice

UDP is a thin layer over IP: datagrams, no connection, no retransmission, no ordering — but it *does* preserve message boundaries (one `sendto` is one `recvfrom`) and has no handshake latency. Use it when timeliness beats completeness (live media, games) or when you build your own reliability (QUIC, which HTTP/3 runs on, does exactly this over UDP). Use TCP when you need the data to arrive correctly and in order, which is most of the time.

## Socket traps

- **Partial reads/writes** (above) — the single most common socket bug.
- **Nagle's algorithm** batches small writes to reduce tiny packets; combined with delayed ACKs it can add latency to a request/response protocol. Set `TCP_NODELAY` when you send small messages that need to go now.
- **`TIME_WAIT`.** After closing, the end that closed first holds the connection in `TIME_WAIT` for a while so late packets can't corrupt a new connection on the same ports. A server restarting may fail to re-bind; use `SO_REUSEADDR`. Many sockets stuck in `TIME_WAIT` is usually normal, not a leak.
- **Blocking vs non-blocking.** A blocking `recv` waits forever by default; set timeouts, or use non-blocking sockets with an event loop (`epoll`/`kqueue`) for many connections. See the language-specific concurrency pages for how this maps to async I/O ([concurrency models](concurrency_models.md)).
- **Byte order.** Multi-byte integers on the wire are big-endian ("network byte order"); convert explicitly, don't assume the host's order.

For how a Go server and client set timeouts and shut down cleanly over TCP, see [HTTP services](../languages/go/http_services.md); for the encryption layer that usually sits on top, see [TLS and HTTPS](tls_and_https.md).

## Footnotes

[^tcp]: W. Eddy, Ed., *Transmission Control Protocol (TCP)*, RFC 9293, §2.2 Key TCP Concepts, 2022. https://www.rfc-editor.org/rfc/rfc9293.html (accessed 2026-12-11).
[^handshake]: *Transmission Control Protocol (TCP)*, RFC 9293, §3.5 Establishing a Connection. https://www.rfc-editor.org/rfc/rfc9293.html (accessed 2026-12-11).
[^handshake2]: *Transmission Control Protocol (TCP)*, RFC 9293, §3.5 (purpose of the three-way handshake). https://www.rfc-editor.org/rfc/rfc9293.html (accessed 2026-12-11).
