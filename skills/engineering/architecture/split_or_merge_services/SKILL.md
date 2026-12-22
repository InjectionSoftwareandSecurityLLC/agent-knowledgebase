---
name: split_or_merge_services
description: >
  Decide whether to split a service out or merge services back, based on real
  forces (deploy/scale/team boundaries) rather than fashion, and do it along a
  genuine seam. Use when a service feels too big, too chatty, or wrongly cut.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/architecture/coupling_cohesion_and_boundaries.md
  - ../../../../wiki/engineering/architecture/architectural_styles.md
  - ../../../../wiki/engineering/architecture/consistency_and_sagas.md
external: []
last_verified: 2026-12-11
---

# Split or Merge Services

**Use this when:** a service feels too large to change safely, two services are so chatty they can't deploy independently, or a boundary was drawn in the wrong place.

## Rules
- **Split only for a named force:** independent deployment, independent scaling, or a clear team boundary. "It's big" is not a reason by itself.
- **Split along a real seam** — a boundary where cohesion is high inside and coupling is low across. Cutting through a tight cluster creates a distributed mess, not a service.
- **If two services must deploy together, change together, or chat constantly across the network, merge them.** That's one thing wearing two hats.
- **A split turns a function call into a network call:** you inherit timeouts, retries, partial failure and (if they share data) eventual consistency and sagas. Count that cost before splitting.
- **Don't share a database between services** — it recouples them through the schema. Each service owns its data.
- **Remember Conway's law:** the split is also a team boundary. Split in a way the org can actually own.
- **Prefer a modular monolith with firm internal boundaries** until a force truly requires separate deployables.

## Steps
1. Name the force driving the change; if there isn't one, stop.
2. Map cohesion and coupling; find the seam (or confirm there isn't one).
3. For a split: introduce the boundary in-process first (module plus interface), then extract across the network once it's proven; give the new service its own data; add failure handling and, if needed, sagas and outbox.
4. For a merge: collapse the services behind one deployable, remove the network hop, keep the internal module boundary.

## Decisions
- If no independent deploy/scale/team need, don't split; strengthen the internal boundary instead.
- If a proposed service would share the other's database, it isn't a separate service yet.
- If unsure, grill the maintainer.
