---
sensitivity: public
---

# Backend

How services talk to each other and to clients over a network, and how they stay
up under load. Covers HTTP as a protocol, API design and evolution, real-time
transports, authentication, and the resilience patterns that keep a service
honest when its dependencies and its callers misbehave.

## Articles
- [HTTP semantics](http_semantics.md) — methods, status codes, headers, caching, as RFC 9110/9111 define them.
- [API design styles](api_design_styles.md) — REST, gRPC and GraphQL, and when each fits.
- [API contracts and evolution](api_contracts_and_evolution.md) — writing the contract down and changing it without breaking clients.
- [Real-time transports](realtime_transports.md) — polling, SSE and WebSocket.
- [Webhooks](webhooks.md) — HTTP callbacks between services: signature verification, fast idempotent receivers, reliable sending with retries.
- [Caching](caching.md) — where to cache, invalidation, and the correctness rule.
- [Sessions, tokens and OAuth](sessions_tokens_and_oauth.md) — how login state is carried; OAuth 2.0 vs OpenID Connect; JWT discipline.
- [Retries, idempotency and timeouts](retries_idempotency_and_timeouts.md) — surviving an unreliable network without acting twice.
- [Rate limiting and load shedding](rate_limiting_and_load_shedding.md) — protecting a service from its callers and from overload.
- [Background jobs and queues](background_jobs_and_queues.md) — moving work out of the request path.
- [Configuration and twelve-factor](configuration_and_twelve_factor.md) — config from the environment, one artifact per environment.

## Skills
Paired how-to lives under [`skills/engineering/backend`](../../../skills/engineering/backend).