---
name: build_service
description: >
  Build an HTTP service that stays up under load: timeouts, config from the
  environment, caching, rate limiting and load shedding, and observability.
  Use when building or hardening a backend service.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/backend/caching.md
  - ../../../../wiki/engineering/backend/rate_limiting_and_load_shedding.md
  - ../../../../wiki/engineering/backend/configuration_and_twelve_factor.md
  - ../../../../wiki/engineering/backend/realtime_transports.md
external: []
---

# Build a Service

**Use this when:** building or hardening an HTTP service.

## Rules
- **Timeouts on both sides:** explicit client timeouts (Go's default client has none), and server read/write/idle timeouts so a slow client can't hold a connection.
- **Config from the environment, validated at startup;** one artifact per all environments; never a secret in the repo ([config](../../../../wiki/engineering/backend/configuration_and_twelve_factor.md)).
- **A concurrency limit in front of every expensive resource** (DB pool, external call) — the simplest load shed.
- **Shed honestly under overload:** bounded queues, reject early with 503+`Retry-After`, protect high-value paths (login, health, paying users).
- **Rate-limit per client** (token bucket), answer excess with 429+`Retry-After`, share the counter across instances.
- **Cache only what tolerates staleness;** set the correctness rule (TTL) first; cache keys include everything that varies the result; never cache private data in a shared cache.
- **Push real-time updates** with the lightest transport that works: polling or SSE before WebSocket ([realtime](../../../../wiki/engineering/backend/realtime_transports.md)).
- **Observe:** structured logs, metrics (latency, error rate, saturation), health and readiness endpoints.

## Steps
1. Load and validate config at startup into a typed struct; fail fast on a missing required value.
2. Build the server with explicit timeouts and a graceful shutdown on SIGINT/SIGTERM.
3. Put limits in front of expensive resources; add rate limiting at the edge.
4. Add caching where a value tolerates staleness; set TTLs from the correctness rule.
5. Wire logs, metrics and health/readiness; load-test to find real capacity before setting limits.

## Decisions
- If latency climbs under load → shed earlier (lower concurrency limit), don't grow unbounded queues.
- If one dependency is flaky → circuit-break it ([call_external_api](../call_external_api/SKILL.md)).
- If unsure → grill the maintainer.
