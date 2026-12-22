---
title: Retries, Idempotency, and Timeouts
summary: How to make calls between services survive failure without making things worse — timeouts, bounded retries with backoff, and idempotency so a retry can't act twice.
sensitivity: public
skills:
  - ../../../skills/engineering/backend/call_external_api/SKILL.md
external: []
last_verified: 2026-12-11
---

# Retries, Idempotency, and Timeouts

> **In short:** Any call across a network can fail, hang, or succeed without you hearing the answer. Three mechanisms keep that from causing outages or double-charges: a *timeout* on every call so a hang doesn't block forever; *bounded retries with exponential backoff and jitter* so a transient failure recovers without a stampede; and *idempotency* so that retrying a request that actually succeeded doesn't do the work twice. The last is the subtle one and the one that matters most for anything that changes state.

A distributed call has three outcomes, not two: success, failure, and *unknown* — the request may have been processed but the response was lost. Designing for that third case is what this is about.

## Timeouts on everything

A call with no timeout can hang forever, and one hung call ties up a connection, a goroutine or a thread; enough of them exhaust the pool and the whole service stalls. So:

- **Every outbound call has a timeout.** Default client timeouts are often infinite — Go's `http.DefaultClient` has none, which is why the [Go HTTP services](../languages/go/http_services.md) guidance is to build an `http.Client` with an explicit `Timeout`.
- **Propagate a deadline** through the call chain (a context/deadline), so a request that has already blown its budget stops rather than doing work whose result nobody awaits.
- **Set server-side timeouts too** (read, write, idle) so a slow client can't hold a connection open indefinitely.

A timeout should reflect the real latency budget, not a guess; too short and you retry calls that would have succeeded, too long and failures take forever to surface.

## Retries, carefully

Retrying a transient failure (a dropped connection, a 503, a timeout) often succeeds. Retrying carelessly turns a brief wobble into an outage. The rules:

- **Only retry what's safe:** idempotent requests (GET, PUT, DELETE) and failures that might be transient (network error, 429, 503). Do **not** blindly retry a non-idempotent POST or a 4xx that means the request itself is wrong.
- **Bound the attempts** — a small fixed number, not "until it works".
- **Exponential backoff:** wait 1s, 2s, 4s… so you back off a struggling service instead of hammering it.
- **Add jitter** — randomise each delay — or every client retries in lockstep and the synchronized waves keep knocking the service over. Jitter is not optional at scale.
- **Respect `Retry-After`** when the server sends it (on 429 and 503).
- **Give up and surface the failure.** A retry budget that never ends just moves the outage.

A **circuit breaker** complements retries: after repeated failures to a dependency, stop calling it for a cooldown and fail fast, so you don't pile retries onto something already down, then probe to see if it recovered.

## Idempotency: the crucial part

Because of the unknown outcome, a client that retries may send a request the server already processed. For a read or an idempotent write that's fine. For "charge this card" or "create this order" it means a double charge or a duplicate order. The fix is an **idempotency key**: the client generates a unique key per logical operation and sends it (the emerging standard is an `Idempotency-Key` HTTP header[^idemkey]); the server records the key with the result, and if the same key arrives again it returns the stored result instead of acting again.

This is what makes retries and webhooks safe. Receiving a webhook, likewise, must be idempotent, because senders retry and the same event arrives twice. Make the server side idempotent and the whole chain becomes safe to retry.

## Putting it together

A robust call to a dependency: set a timeout; make the operation idempotent (an idempotency key for a state change); retry only on transient failures, a bounded number of times, with exponential backoff and jitter; honour `Retry-After`; trip a circuit breaker if the dependency is clearly down; and on final failure, fail cleanly with a clear error rather than hanging. None of this is exotic, and leaving any piece out is a common cause of cascading outages and duplicate side effects.

## Further reading

- IETF, [*The Idempotency-Key HTTP Header Field*](https://datatracker.ietf.org/doc/html/draft-ietf-httpapi-idempotency-key-header): the standard taking shape for idempotent requests.
- [HTTP semantics](http_semantics.md): which methods are safe to retry and why.

## References

[^idemkey]: J. Idelberger, S. Dalal, *The Idempotency-Key HTTP Header Field*, IETF Internet-Draft. https://datatracker.ietf.org/doc/html/draft-ietf-httpapi-idempotency-key-header (accessed 2026-12-11).
