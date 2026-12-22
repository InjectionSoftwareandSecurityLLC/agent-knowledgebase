---
name: estimate_capacity
description: >
  Size a system before building it with back-of-the-envelope math, sanity-check
  with Little's law, and reason in tail percentiles rather than averages. Use
  when choosing capacity, a design's scale, or an SLO.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/fundamentals/probability_and_estimation_for_engineers.md
  - ../../../../wiki/engineering/fundamentals/memory_hierarchy_and_caches.md
  - ../../../../wiki/engineering/fundamentals/processes_threads_and_scheduling.md
external: []
last_verified: 2026-12-11
---

# Estimate Capacity

**Use this when:** choosing how much hardware a system needs, judging whether a design scales, or setting an SLO.

## Rules
- **Estimate in orders of magnitude first.** Break the quantity into factors you can each guess within 10x (users × actions/user/day × bytes/action); keep one or two significant figures. The goal is to tell a server from a fleet, not to be exact.
- **Anchor to known numbers:** ~86,400 s/day (~10^5), a few hundred random IOPS per disk, tens of cores and tens of GB RAM per machine, and the relative latencies of memory/SSD/network/disk.
- **Sanity-check with Little's law: concurrency = throughput × latency.** Size pools/workers from it (2,000 rps × 50 ms = 100 in flight). If in-flight count climbs while throughput is flat, a queue is forming.
- **Reason in percentiles, not averages.** Set and alert on p99 (and p999 where it matters); the mean hides the tail users feel. Fan-out makes a rare slow dependency the common end-to-end case.
- **Multiply probabilities at scale.** A per-request "one in a million" happens many times a day at thousands of rps — design retries/idempotency/redundancy for it.
- **An estimate is a hypothesis.** Check it against measurements once the system runs; a 1000x miss is a wrong assumption to find now, not later.

## Steps
1. Write the target quantity as a product of per-factor guesses; convert to common units; keep 1–2 sig figs.
2. Compare to anchors; if it's orders of magnitude from intuition, find the wrong assumption.
3. Apply Little's law to size concurrency/pools.
4. State targets as tail percentiles; set SLOs and alerts on them ([reliability and SLOs](../../../../wiki/engineering/infrastructure/reliability_and_slos.md)).
5. Re-estimate from real measurements after launch.

## Decisions
- If a number is quoted as an average latency → ask for p99 before trusting it.
- If an estimate is off by 1000x from a sanity anchor → it's a wrong assumption, not an edge case.
- If unsure → grill the maintainer.
