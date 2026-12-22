---
title: Probability and Estimation for Engineers
summary: "The small amount of probability and arithmetic that pays off daily — back-of-the-envelope capacity estimates, why averages lie and tail latency rules user experience, Little's law relating load to latency, and sanity-checking with orders of magnitude."
sensitivity: public
skills:
  - ../../../skills/engineering/fundamentals/estimate_capacity/SKILL.md
external: []
last_verified: 2026-12-11
---

# Probability and Estimation for Engineers

> **In short:** You rarely need deep statistics, but a few habits catch mistakes before they become incidents. Estimate capacity in orders of magnitude before building, so you notice when a design is off by 1000x. Distrust the average: latency is skewed, and the experience your users actually get lives in the tail (p99), not the mean. Use Little's law to connect throughput, concurrency and latency. And when probabilities multiply over many independent events (requests, machines), rare per-event failures become common at scale.

Most engineering decisions are made under uncertainty with rough numbers. A little quantitative discipline turns guesses into estimates you can defend.

## Back-of-the-envelope estimation

Before building, estimate the scale: requests per second, bytes per request, total storage per year, fan-out per operation. The goal is not precision but the right *order of magnitude* — enough to tell a single server from a fleet, a few gigabytes from a few petabytes. The method:

1. Write the quantity as a product of factors you can each guess within 10x (users × actions-per-user-per-day × bytes-per-action).
2. Convert to a common unit; keep only one or two significant figures.
3. Compare to known anchors: seconds in a day ≈ 86,400 (~10^5), a disk does a few hundred random IOPS, a machine has tens of cores and tens of GB of RAM, the relative cost of memory vs SSD vs network vs disk ([memory hierarchy and caches](memory_hierarchy_and_caches.md)).

An estimate that lands three orders of magnitude from reality is usually a wrong assumption, not bad luck — which is exactly the error you wanted to catch before writing code. Revisit it against measurements once the system runs; an estimate is a hypothesis, not a result.

## Averages lie; the tail rules

Report latency as percentiles, not a mean. Latency distributions are right-skewed: a handful of very slow requests pull the average up while most requests are fast, so the mean describes no real request. Worse, the slow tail is what users feel and what cascades:

- **p50 (median)** is the typical request; **p99** is the slowest 1%.
- A request that fans out to many backends is as slow as its *slowest* dependency, so a rare per-backend slow case becomes the common end-to-end case. With enough fan-out, p99 of the parts becomes p50 of the whole.
- Set SLOs on tail percentiles, and alert on them, not on averages ([reliability and SLOs](../infrastructure/reliability_and_slos.md)).

A mean is also wrecked by a single outlier; a percentile is robust to it. When someone shows you an average latency, ask for the p99.

## Little's law

For any stable system, the average number of items in it equals the arrival rate times the average time each spends in it: **L = λ × W**. In a service, concurrency = throughput × latency. It is exact for any stable queue and needs no assumptions about the distribution, which makes it a fast sanity check:

- A service handling 2,000 requests/second at 50 ms average latency has, on average, 2,000 × 0.05 = **100 requests in flight** — so a connection/worker pool of 10 is a bottleneck and one of 100,000 is waste.
- If latency rises under load while throughput is flat, the number in flight is climbing — a queue is forming upstream.

## Probabilities multiply at scale

Rare events stop being rare when you repeat them. If one request fails independently with probability p, the chance that at least one of n fails is 1 − (1 − p)^n, which approaches certainty as n grows: a "one in a million" per-request error happens several times a day at a few thousand requests per second. The same arithmetic drives hash-collision risk (the birthday bound; see [hashing](hashing.md)) and why a fleet of thousands of machines always has something broken. Design for the rare event — retries, idempotency, redundancy — because at scale it is not rare.

For the estimation workflow as a checklist, see [estimate capacity](../../../skills/engineering/fundamentals/estimate_capacity/SKILL.md).
