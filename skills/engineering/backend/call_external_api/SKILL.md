---
name: call_external_api
description: >
  Call another service or third-party API without letting its failures take
  you down: timeouts, bounded retries with backoff and jitter, idempotency
  keys, and circuit breaking. Use for any outbound call across a network.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/backend/retries_idempotency_and_timeouts.md
external: []
---

# Call an External API

**Use this when:** making any call across a network to a service or third-party API, especially one that changes state.

## Rules
- **Every call has a timeout.** Never use a client with an infinite default (Go's `http.DefaultClient`); build one with an explicit `Timeout`. Propagate a deadline through the chain.
- **Only retry what's safe:** idempotent methods and transient failures (network error, 429, 503). Never blindly retry a non-idempotent POST or a 4xx.
- **Bounded retries, exponential backoff, with jitter;** honour `Retry-After`.
- **Send an idempotency key for state-changing calls** so a retry after an unknown outcome can't act twice.
- **Circuit-break a failing dependency:** after repeated failures, fail fast for a cooldown, then probe.
- **On final failure, fail cleanly** with a clear error — don't hang or swallow it.
- **Never put credentials in the URL;** use `Authorization`. Keep the API's secret in config, not code.

## Steps
1. Build a client with an explicit timeout; carry a deadline/context.
2. Make the operation idempotent (idempotency key for state changes).
3. Wrap the call in bounded retry + backoff + jitter, retrying only transient failures and honouring `Retry-After`.
4. Add a circuit breaker per dependency; surface a clear error on give-up; emit metrics (latency, failures, breaker state).

## Decisions
- If the outcome is unknown (timeout after send) → rely on the idempotency key and retry; don't assume it failed.
- If a dependency is down → circuit-break and degrade; don't let retries amplify its outage.
- If unsure → grill the maintainer.
