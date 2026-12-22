---
title: Real-Time Transports
summary: The ways a server pushes updates to clients — polling, long polling, Server-Sent Events, WebSocket and webhooks — and which to choose.
sensitivity: public
skills:
  - ../../../skills/engineering/backend/build_service/SKILL.md
external: []
last_verified: 2026-12-11
---

# Real-Time Transports

> **In short:** HTTP is request-response: the client asks, the server answers. To get updates *to* a client you either have it ask repeatedly (polling), hold a request open (long polling), stream one way over a kept-open response (Server-Sent Events), open a two-way channel (WebSocket), or — for server-to-server — call the other system back (webhooks). Choose by direction, frequency and how much infrastructure you want to run.

"Real time" on the web is a workaround for HTTP's one-way nature. The options trade simplicity against immediacy and against how well they survive proxies, load balancers and reconnects.

## The options

**Polling.** The client requests on a timer (every few seconds). Trivial to build, works everywhere, and the right answer for infrequent or non-urgent updates. The cost is wasted requests when nothing changed, and latency up to the interval. Use conditional requests (`ETag`/`304`) to make empty polls cheap.

**Long polling.** The client makes a request and the server holds it open until there's something to send or a timeout, then the client immediately re-requests. Lower latency than polling with less waste, and it works over plain HTTP, but it ties up a connection per client and is fiddly to get right. Largely superseded by SSE and WebSocket where those are available.

**Server-Sent Events (SSE).** A single HTTP response the server keeps open and streams text events down. It is one-directional (server to client), built into browsers via `EventSource`, and the browser reconnects automatically, resuming from the last event id.[^sse] It is ideal for a feed of updates — notifications, progress, a live log, LLM token streams — where the client only needs to listen. It rides ordinary HTTP, so it passes through most infrastructure, though old HTTP/1.1 setups limit concurrent connections per host (HTTP/2 removes that). The maintainer's own Go service streams campaign progress over SSE.

**WebSocket.** A single connection upgraded from HTTP to a full two-way channel, after which either side sends messages anytime. It is the choice for genuinely bidirectional, low-latency interaction — chat, multiplayer, collaborative editing. The costs: it is not plain HTTP after the upgrade, so some proxies and load balancers need configuring; you handle reconnection and message framing yourself; and a stateful connection per client complicates horizontal scaling (you need a shared backplane to broadcast across server instances).

**Webhooks.** Not a browser transport but the server-to-server equivalent: instead of system B polling system A, A sends B an HTTP POST when an event happens. B exposes a URL; A calls it. This is how Stripe, GitHub and the like notify you. The things that make webhooks reliable are covered under [retries and idempotency](retries_idempotency_and_timeouts.md): the receiver must verify the signature, respond fast (do the work asynchronously), be idempotent (the same event can arrive twice), and the sender must retry with backoff.

## Choosing

| Need | Use |
|---|---|
| Occasional, non-urgent updates | Polling (with conditional requests) |
| Server → client stream, listen-only, in a browser | Server-Sent Events |
| Two-way, low-latency interaction | WebSocket |
| One system notifying another | Webhooks |
| Simplest thing that could work | Polling first; add more only when it's not enough |

The honest default is to start with polling or SSE and reach for WebSocket only when you truly need the client to push too. A kept-open connection (SSE or WebSocket) is cheap per message but costly in concurrency and in scaling complexity, so don't take it on for updates that polling would serve.

## Scaling kept-open connections

Both SSE and WebSocket hold a connection per client, which changes how you scale. Across several server instances, an event produced on one must reach clients connected to another, so you need a shared publish/subscribe layer (Redis, NATS, a message broker) behind them. Plan for reconnection storms too: if a server restarts, every client reconnects at once — stagger with jitter.

## Further reading

- MDN, [*Using server-sent events*](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events): the client API and the reconnection/event-id model.

## References

[^sse]: MDN Web Docs, *Using server-sent events*. https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events (accessed 2026-12-11).
