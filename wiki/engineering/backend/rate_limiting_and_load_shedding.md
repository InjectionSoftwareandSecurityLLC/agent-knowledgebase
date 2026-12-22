---
title: Rate Limiting and Load Shedding
summary: How to protect a service from too much traffic — limiting per client, and shedding load when overwhelmed — and the algorithms behind each.
sensitivity: public
skills:
  - ../../../skills/engineering/backend/build_service/SKILL.md
external: []
last_verified: 2026-12-11
---

# Rate Limiting and Load Shedding

> **In short:** A service has finite capacity, and two problems overrun it: one client sending too much, and total demand exceeding what you can serve. Rate limiting caps each client (token bucket is the usual algorithm) and answers excess with `429 Too Many Requests`. Load shedding protects the whole service when it's saturated by dropping or degrading work early, answering `503 Service Unavailable` — because serving some requests well beats failing all of them slowly.

Without limits, a single misbehaving client or a traffic spike takes the service down for everyone. These two techniques keep a busy service stable rather than letting it collapse.

## Rate limiting: cap each client

Rate limiting restricts how much one client (by API key, user, or IP) may do in a window. The common algorithms:

| Algorithm | How | Trade-off |
|---|---|---|
| Fixed window | N requests per clock minute | Simple; allows a 2N burst across a window boundary |
| Sliding window | N over the trailing minute | Smoother; a little more state |
| Token bucket | Tokens refill at a steady rate; each request spends one; a full bucket allows a burst | Allows controlled bursts; the usual choice |
| Leaky bucket | Requests drain at a fixed rate | Smooths output, no bursts |

Token bucket is the common default because it allows a short burst (up to the bucket size) while holding the long-run rate — which matches how real clients behave. When a client exceeds the limit, return **`429 Too Many Requests`** with a **`Retry-After`** header so a well-behaved client backs off ([HTTP semantics](http_semantics.md)). Tell clients their limit and remaining quota in response headers.

Across several instances the counter must be shared (commonly in Redis), or each instance enforces only its own slice of the limit. Decide what to limit on: per API key for a paid API, per user for an app, per IP as a blunt last resort (shared NATs make IP imperfect).

## Load shedding: protect the whole service

Rate limiting is per client; load shedding is about *total* load. When a service is saturated — queues backing up, latency climbing — continuing to accept everything makes it slower for everyone until it falls over. Shedding means refusing or degrading work early so the rest succeeds:

- **Reject early with `503`** (and `Retry-After`) when a concurrency limit or queue depth is exceeded, before the request consumes expensive resources.
- **Prioritise:** shed low-value traffic first (background, batch, anonymous) and protect high-value (paying users, health checks, the login path).
- **Degrade gracefully:** serve a cached or partial response instead of the full expensive one under load.
- **Bound your queues.** An unbounded queue doesn't absorb overload, it hides it and adds latency until everything times out. A bounded queue that rejects when full sheds load honestly.

## Timeouts are load shedding too

A request that has already exceeded its deadline is work whose result nobody will use. Cancelling it ([retries and timeouts](retries_idempotency_and_timeouts.md)) frees capacity for requests that can still succeed — shedding by another name. Propagating deadlines so downstream work stops when the client has given up is one of the cheapest stability wins.

## Rules

- **Put a concurrency limit in front of every expensive resource** (a database pool, an external call). It's the simplest effective shed.
- **Make the limits observable:** emit metrics for rejections so you see when you're shedding and can scale or tune.
- **Return the right status:** `429` for "you, specifically, too much"; `503` for "the service, overall, too much". Clients and infrastructure treat them differently.
- **Load-test to find the real capacity** before setting limits; a guessed limit either wastes capacity or doesn't protect.

## Further reading

- [HTTP semantics](http_semantics.md): `429`, `503` and `Retry-After`, the vocabulary of saying "slow down".
- Google SRE book, *Handling Overload*: the reasoning behind shedding and graceful degradation.

## References

Algorithm descriptions and status-code semantics verified against RFC 9110 (accessed 2026-12-11); the operational guidance is standard practice drawn from it and the SRE literature.
