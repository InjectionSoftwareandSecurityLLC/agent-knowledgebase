---
name: design_system
description: >
  Design a system's structure: find the boundaries, choose a style no grander
  than the problem, keep services stateless with state in backing services, and
  write down the decisions. Use when starting a system or a major component.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/architecture/coupling_cohesion_and_boundaries.md
  - ../../../../wiki/engineering/architecture/architectural_styles.md
  - ../../../../wiki/engineering/architecture/distributed_systems.md
  - ../../../../wiki/engineering/architecture/domain_modeling.md
  - ../../../../wiki/engineering/architecture/resilience_patterns.md
  - ../../../../wiki/engineering/architecture/consistency_and_sagas.md
  - ../../../../wiki/engineering/architecture/design_patterns.md
  - ../../../../wiki/engineering/architecture/scaling.md
external: []
last_verified: 2026-12-11
---

# Design a System

**Use this when:** starting a new system or a major component, or reworking one whose structure is fighting you.

## Rules
- **Find boundaries by what changes together and talks most.** High cohesion inside a boundary, loose coupling across it. Draw the seams before the boxes.
- **Pick the least grand style that fits.** Start with a modular monolith; reach for microservices only when a named force (independent deploy/scale, team autonomy) requires it, and accept the distributed-systems cost that comes with them.
- **Keep request-handling services stateless and share-nothing;** put all persistent and session state in backing services. No sticky sessions, no local files that matter. This is what lets you scale out and lose instances safely.
- **Prefer one database and one process you can reason about** until a real limit forces otherwise. Don't distribute a problem you don't have.
- **At every network boundary assume partial failure:** timeouts, bounded retries, idempotency, a circuit breaker. A remote call is not a local call.
- **Don't invent consensus or distributed transactions.** Use a store or library (Raft and the like); across services use sagas plus outbox plus idempotent consumers and accept eventual consistency.
- **Record significant decisions as ADRs** as you make them; draw the system in C4 at the levels that earn their keep.
- **Shape teams to the architecture you want** (Conway's law) — the org structure wins otherwise.

## Steps
1. State the problem, the real quality needs (load, latency, availability) and the constraints. Measure or estimate; don't guess the scale.
2. Identify the boundaries (domains, things that change together); name what each owns.
3. Choose the simplest style and deployment shape that meets the needs; justify any distribution by a named force.
4. Make services stateless; place state in backing services; plan failure at each boundary.
5. Write the key decisions as ADRs and a context/container diagram; revisit as load and the domain change.

## Decisions
- If a force doesn't demand distribution, keep it in one deployable (modular monolith).
- If two parts always change and deploy together, that's one boundary, not two services.
- If unsure, grill the maintainer.
