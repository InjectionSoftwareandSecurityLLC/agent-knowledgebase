---
name: webhooks
description: >
  Send and receive webhooks reliably: signature verification, fast idempotent
  receivers, and retries with backoff on the sending side. Use when one system
  must notify another over HTTP.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/backend/webhooks.md
  - ../../../../wiki/engineering/backend/realtime_transports.md
  - ../../../../wiki/engineering/backend/retries_idempotency_and_timeouts.md
external: []
---

# Webhooks

**Use this when:** building a receiver for a provider's webhooks, or sending webhooks to others.

## Rules (receiving)
- **Verify the signature** before trusting the payload; reject anything unsigned or mismatched. The endpoint is public, so anyone can POST to it.
- **Respond fast (2xx) and do the work asynchronously** — acknowledge receipt, then process on a queue ([background_jobs](../background_jobs/SKILL.md)). Slow handlers cause the sender to time out and retry.
- **Be idempotent:** the same event will arrive more than once. Record the event id; ignore a repeat.
- **Don't trust ordering;** events can arrive out of order. Reconcile against the sender's current state if order matters.
- **Return the right status:** 2xx to accept, 4xx for a bad/unverifiable request (sender shouldn't retry), 5xx if you failed transiently (sender should retry).

## Rules (sending)
- **Sign every payload** (HMAC over the body with a shared secret) and document verification for receivers.
- **Retry with bounded exponential backoff and jitter** on non-2xx; give up to a dead-letter after N, and expose a way to replay.
- **Send a stable event id** so receivers can dedupe, and a timestamp so they can detect staleness.
- **Time out fast** and treat a slow receiver as a failure to retry.

## Steps
1. Receiving: expose an endpoint; verify signature; enqueue the event; return 2xx; process idempotently off the request.
2. Sending: on an event, sign and POST; retry transient failures with backoff; dead-letter after the budget; offer replay.

## Decisions
- If a receiver is consistently slow → it's failing; your retries will pile up, so alert rather than retry indefinitely.
- If you can't verify a signature → reject; never process an unverified webhook.
- If unsure → grill the maintainer.
