---
title: Estimation and Delivery
summary: "How to measure software delivery with the DORA metrics, why small batches improve both speed and stability, and how to treat estimates and productivity numbers without fooling yourself."
sensitivity: public
skills: []
external: []
last_verified: 2026-12-11
---

# Estimation and Delivery

> **In short:** Measure delivery by how fast changes reach users and how often they go wrong, per service, and use the numbers to start conversations rather than to rank people. The most reliable way to improve both speed and stability is to make each change smaller.

Two questions come up in every team: how long will this take, and how well are we delivering? The honest answer to the first is a range, and the best answer to the second comes from a handful of measures that DORA, the DevOps Research and Assessment program, has studied for years.

## The five delivery measures

DORA, now a program run by Google Cloud, describes five software delivery performance metrics that it says predict better organisational performance and well-being for team members.[^metrics] They fall into two groups.[^metrics]

| Group | Metric | What it counts |
|---|---|---|
| Throughput | Change lead time | Time from a change being committed to version control to it being deployed in production |
| Throughput | Deployment frequency | Number of deployments over a period, or the time between them |
| Throughput | Failed deployment recovery time | Time to recover from a deployment that fails and needs immediate intervention |
| Instability | Change fail rate | Ratio of deployments that need immediate intervention, likely a rollback or a hotfix |
| Instability | Deployment rework rate | Ratio of deployments that are unplanned but happen as a result of an incident in production |

DORA's research, in its words, has repeatedly demonstrated that speed and stability are not tradeoffs: the metrics are correlated for most teams, so top performers do well across all five and low performers poorly.[^metrics] The older "four keys" model used mean time to restore; the guide notes the move from that to failed deployment recovery time and points to a history page for the reasoning.[^metrics]

Here is a small calculation of three of them from a deployment log:

<!-- check: run -->
```python
from datetime import datetime
from statistics import median

# (committed, deployed, needed_immediate_fix)
deploys = [
    ("2026-11-02 09:00", "2026-11-02 15:30", False),
    ("2026-11-03 10:00", "2026-11-04 11:00", False),
    ("2026-11-05 08:15", "2026-11-05 09:45", True),
    ("2026-11-09 13:00", "2026-11-10 10:00", False),
    ("2026-11-12 09:30", "2026-11-12 16:00", False),
]


def parse(s):
    return datetime.strptime(s, "%Y-%m-%d %H:%M")


lead = [parse(d) - parse(c) for c, d, _ in deploys]
span_days = (parse(deploys[-1][1]) - parse(deploys[0][1])).days or 1
print("deployments:", len(deploys))
print("median change lead time:", median(lead))
print("change fail rate:", sum(f for *_, f in deploys) / len(deploys))
print("deploys per week:", round(len(deploys) / (span_days / 7), 1))
```

<!-- check: output -->
```text
deployments: 5
median change lead time: 6:30:00
change fail rate: 0.2
deploys per week: 3.5
```

Five rows is far too few to mean anything; the point is that these measures come from data you already have: version-control timestamps, deployment records and incident tickets.

## Using the numbers well

DORA lists pitfalls itself.[^metrics]

- **Metrics as goals.** A target such as every application deploying several times a day invites gaming; DORA names Goodhart's law here.
- **One metric to rule them all.** Use several, including some in tension.
- **Comparing different things.** The metrics are meant for one application or service at a time; comparing a mobile app with a mainframe system misleads.
- **Competing.** The aim is to improve your own team over time, not to beat another.
- **Measuring instead of improving.** Do not spend months building integrations for precise data; DORA suggests starting with conversations and its Quick Check.

Fowler's older and wider warning is that software has no reliable way to measure productivity, because output cannot be measured; lines of code in particular is a poor proxy.[^prod] Treat any single number about individual output with deep suspicion.

## Small batches

The most repeated recommendation in the DORA material is to reduce batch size. The guide says that smaller changes are easier to rationalise, easier to move through delivery, and easier to recover from, and that this contributes to both throughput and stability.[^metrics] The capability page adds that small batches shorten the time to get feedback, make problems easier to triage, and, it says, predict software delivery and organisational performance.[^batches]

In practice that means:

- Split work into slices that can each ship alone, behind a flag if needed; see [Deployment Strategies](../build_and_release/deployment_strategies.md).
- Merge to the shared branch often. DORA's trunk-based development page gives concrete practices: three or fewer active branches, and merging to trunk at least once a day.[^tbd]
- Keep pull requests small; see [Code Review](code_review.md).
- Run an automated build and tests on every change; see [Continuous Integration](../build_and_release/continuous_integration.md).

## Estimating

Estimates are guesses with error bars. Fowler notes that estimates of effort and of the cost of cleaning up cruft have low accuracy, so decisions should not hang on false precision.[^debt] Some habits that follow:

- **Give a range, with a reason.** *three to eight days, depending on whether the vendor API supports batch calls* is more useful than *five days*.
- **Estimate the pieces you can see, and name what you cannot.** Unknowns are where overruns come from; spend time on them first, as a prototype or a spike.
- **Break work down until slices are small.** Small items are easier to estimate, and the errors tend to be smaller too. That is a judgement, not a measured result.
- **Track what actually happens.** Compare past estimates with outcomes for your own team. It is the only calibration that fits you.
- **Prefer flow to promises.** If you ship small changes steadily, how long a typical change takes is observable from the data above, and a forecast can be based on it.

For the arithmetic of ranges and orders of magnitude, see [Probability and Estimation for Engineers](../fundamentals/probability_and_estimation_for_engineers.md).

## Delivery is more than metrics

Numbers describe symptoms. The causes sit in capabilities: continuous integration, trunk-based development, automated tests, a deployable pipeline, and a team that learns from incidents. DORA's guide recommends gathering the whole cross-functional team, setting a baseline, discussing friction in the delivery process, committing to improve the biggest constraint, and then checking progress.[^metrics] See [Reliability and SLOs](../infrastructure/reliability_and_slos.md) and [Incident Response](../infrastructure/incident_response.md) for the operating side.

## References

[^metrics]: Nathen Harvey, *DORA's software delivery performance metrics*, DORA, last updated January 2026. https://dora.dev/guides/dora-metrics/ (accessed 2026-12-11).
[^batches]: DORA, *Capabilities: Working in small batches*. https://dora.dev/capabilities/working-in-small-batches/ (accessed 2026-12-11).
[^tbd]: DORA, *Capabilities: Trunk-based development*. https://dora.dev/capabilities/trunk-based-development/ (accessed 2026-12-11).
[^prod]: Martin Fowler, *Cannot Measure Productivity*, 2003. https://martinfowler.com/bliki/CannotMeasureProductivity.html (accessed 2026-12-11).
[^debt]: Martin Fowler, *Technical Debt*, 2019. https://martinfowler.com/bliki/TechnicalDebt.html (accessed 2026-12-11).
