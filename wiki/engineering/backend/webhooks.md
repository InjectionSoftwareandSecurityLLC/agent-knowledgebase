---
title: Webhooks
summary: "HTTP callbacks that let one system notify another when something happens: why the receiver must verify a signature, respond fast and process idempotently, and why the sender must retry with backoff, sign payloads, and carry a stable event id."
sensitivity: public
skills:
  - ../../../skills/engineering/backend/webhooks/SKILL.md
external: []
last_verified: 2026-12-11
---

# Webhooks

> **In short:** A webhook is a *reverse API call* — instead of you polling a provider for changes, the provider makes an HTTP POST to a URL you expose when an event happens. That inverts the trust and reliability problems. Because the endpoint is public, the **receiver** must verify a signature before trusting the body, respond with a `2xx` fast and do the real work asynchronously, and process **idempotently** because the same event will arrive more than once. The **sender** must sign every payload, carry a stable event id and timestamp, and **retry with bounded backoff** since the receiver will sometimes be down. Webhooks are the push half of the choice laid out in [realtime transports](realtime_transports.md), and they lean entirely on the discipline in [retries, idempotency and timeouts](retries_idempotency_and_timeouts.md).

## Why webhooks exist

The alternative to a webhook is **polling**: asking "has anything changed?" on a timer. Polling wastes requests when nothing changed and still adds latency when something does. A webhook flips it — the provider tells you the moment an event occurs — so it is the efficient way for one system to learn about another's events (a payment succeeded, a build finished, a PR opened). The cost of that efficiency is that you now run a public HTTP endpoint that strangers can call, and you depend on someone else's delivery reliability.

## Receiving: the four rules

A webhook receiver is a public endpoint, so treat every request as hostile until proven otherwise.

1. **Verify the signature first.** The sender signs the raw body (typically HMAC-SHA256 with a shared secret) and puts the signature in a header. Recompute it over the exact bytes received and compare in constant time *before* parsing or acting on anything. Reject unsigned or mismatched requests. (Signature verification is a security concern; the mechanics live in the security domain.)

<!-- check: run -->
```python
import hmac, hashlib
SECRET = b"whsec_example"
def valid(body: bytes, sig_header: str) -> bool:
    expected = hmac.new(SECRET, body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig_header)   # constant-time compare
body = b'{"event":"payment.succeeded","id":"evt_123"}'
good = hmac.new(SECRET, body, hashlib.sha256).hexdigest()
print(valid(body, good), valid(body, "deadbeef"))
```
<!-- check: output -->
```text
True False
```

2. **Respond fast, work later.** Acknowledge with a `2xx` as soon as you've stored the event, then process it off the request on a queue ([background jobs and queues](background_jobs_and_queues.md)). A slow handler makes the sender time out and retry, multiplying load.

3. **Be idempotent.** The same event *will* be delivered more than once (that is how at-least-once delivery recovers from a timed-out ack). Record each event id and ignore a repeat, so reprocessing is harmless — the core idea of [retries, idempotency and timeouts](retries_idempotency_and_timeouts.md).

4. **Don't assume order.** Events can arrive out of order or delayed. If order matters, reconcile against the sender's current state (re-fetch the resource) rather than treating the payload as the latest truth.

The **status code you return is a signal to the sender**, following ordinary [HTTP semantics](http_semantics.md): `2xx` means accepted (stop retrying), a `4xx` means the request is bad or unverifiable (don't retry — retrying won't help), and a `5xx` means you failed transiently (please retry).

## Sending: reliable delivery

If you are the provider emitting webhooks, you own the reliability the receiver can't:

- **Sign every payload** (HMAC over the body) and document the verification steps for receivers.
- **Carry a stable event id and a timestamp** so receivers can dedupe and detect staleness.
- **Retry on failure with bounded exponential backoff and jitter**, then move to a **dead-letter** store after a budget of attempts, and expose a way to **replay** from there. This is the sender side of [retries, idempotency and timeouts](retries_idempotency_and_timeouts.md).
- **Time out fast** and count a slow receiver as a failure to retry, not a request to hold open.
- Expect receivers to be idempotent, which frees you to deliver **at least once** rather than attempting the much harder exactly-once.

## Webhooks among the alternatives

Webhooks are server-to-server push over plain HTTP. When the consumer is a browser that needs a live stream, reach instead for SSE or WebSocket ([realtime transports](realtime_transports.md)). When you can't expose a public endpoint (behind a firewall, on a laptop), the consumer polls or holds a long-lived outbound connection instead. Choose webhooks when both ends are services and the events are discrete and occasional.

## Related

- [retries, idempotency and timeouts](retries_idempotency_and_timeouts.md) — the reliability spine both sides depend on.
- [realtime transports](realtime_transports.md) — webhooks vs SSE, WebSocket and polling.
- [background jobs and queues](background_jobs_and_queues.md) — where a receiver does the real work.
- [HTTP semantics](http_semantics.md) — the status codes that coordinate retries.
- [Defending Agents Triggered by Email, Webhooks and Chat](../../defensive_security/ai_defense/inbound_agent_defense.md) — defending it in operation (Defensive Security).
