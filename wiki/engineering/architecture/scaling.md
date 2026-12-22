---
title: Scaling
summary: "Scaling up versus out, why stateless share-nothing services scale out easily while state is the hard part, and the order to reach for tools — measure, cache, scale the stateless tier, then scale the data."
sensitivity: public
skills:
  - ../../../skills/engineering/architecture/design_system/SKILL.md
external: []
last_verified: 2026-12-11
---

# Scaling

> **In short:** Scaling is making a system handle more load. **Vertical** scaling buys a bigger machine — simple, but it hits a ceiling. **Horizontal** scaling adds machines — it goes much further but only works cleanly for *stateless* parts. The reliable recipe is to keep the request-handling tier stateless and share-nothing so you can add copies behind a load balancer, and push all state into backing services that you scale separately (and harder). Scale in order: measure first, then cache, then add stateless instances, and only then take on the real work of scaling the data tier. Don't scale before you've measured.

More load — more requests, data or work — eventually exceeds what one machine does. There are two directions to grow, and they are not equally easy.

## Up versus out

- **Vertical (scale up):** a bigger machine — more CPU, memory, faster disk. Zero architectural change, so it's the first thing to try. But "an individual VM can only grow so large",[^conc] and cost rises faster than capacity near the top. It is a ceiling, not a strategy.
- **Horizontal (scale out):** more machines, load spread across them. Effectively unbounded, and it adds redundancy (lose one of many, keep serving). The catch: it only works cleanly when the thing you're copying holds no local state.

## Why statelessness is the whole game

A stateless service keeps nothing between requests that a later request depends on — any instance can serve any request. The twelve-factor model states it directly: "[e]xecute the app as one or more stateless processes",[^proc] and "[t]welve-factor processes are stateless and share-nothing"; "[a]ny data that needs to persist must be stored in a stateful backing service, typically a database".[^proc] That property is exactly what makes scaling out cheap: "[t]he share-nothing, horizontally partitionable nature of twelve-factor app processes means that adding more concurrency is a simple and reliable operation".[^conc]

The classic violation is **sticky sessions** — caching a user's session in one process's memory and pinning that user to that process. The twelve-factor guidance is blunt: "[s]ticky sessions are a violation of twelve-factor and should never be used or relied upon",[^proc] because they break the interchangeability that scaling out relies on. Put session state in a shared store (e.g. Redis) instead; then any instance serves any user and you can add or lose instances freely.

## State is the hard part

The stateless tier scales out almost for free. The data does not: every copy of the data must be kept consistent, and a single primary can only take so many writes. So the database is usually the real scaling problem, and it has its own toolkit covered elsewhere:

- **Read load →** add read replicas and route reads to them ([replication and partitioning](../data/replication_and_partitioning.md)).
- **Write load / size →** partition or shard, accepting the loss of easy cross-partition joins and transactions ([replication and partitioning](../data/replication_and_partitioning.md)).
- **Repeated reads →** cache, trading staleness for load removed ([caching](../backend/caching.md)).
- **Spiky or hostile load →** rate-limit and shed, so overload degrades instead of collapsing ([rate limiting and load shedding](../backend/rate_limiting_and_load_shedding.md)).

Moving state across machines also drags in the distributed-systems trade-offs — consistency versus availability under a partition, and latency versus consistency otherwise ([distributed systems](distributed_systems.md)).

## Limits that bite

- **Not everything parallelises.** The serial fraction of a job caps the speedup from adding workers — past a point, more machines barely help. Find the actual bottleneck (often one shared resource: the database, a lock, a single queue) rather than adding capacity around it.
- **Scaling out multiplies operational cost** — more instances to deploy, observe and pay for. Vertical scaling or simply removing work (a cache, a cheaper query) is often the better first move.
- **Asynchrony absorbs spikes.** Work that needn't be synchronous can go on a queue and be processed at a steady rate, turning a traffic spike into a longer queue instead of a melted service ([background jobs and queues](../backend/background_jobs_and_queues.md)).

## The order to reach for tools

1. **Measure.** Find the real bottleneck (latency, saturation, the slow query) before changing anything — capacity added away from the bottleneck does nothing.
2. **Remove or cache work** at the bottleneck.
3. **Scale the stateless tier out** behind a load balancer; make sure it truly is stateless (no sticky sessions, no local files that matter).
4. **Scale the data tier** — replicas for reads, partitioning for writes/size — last, because it's the hardest and least reversible.

Design for this from the start by keeping services stateless and state in backing services ([design a system](../../../skills/engineering/architecture/design_system/SKILL.md)); retrofitting statelessness later is far more painful than building it in.

## Footnotes

[^proc]: A. Wiggins, *The Twelve-Factor App*, VI. Processes. https://12factor.net/processes (accessed 2026-12-11).
[^conc]: A. Wiggins, *The Twelve-Factor App*, VIII. Concurrency. https://12factor.net/concurrency (accessed 2026-12-11).
