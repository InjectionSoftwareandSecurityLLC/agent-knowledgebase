---
title: Deployment Strategies
summary: "How to put a new version into production with less risk: recreate, rolling, blue-green and canary releases, feature flags, and how to roll back or roll forward, including the database trap."
sensitivity: public
skills:
  - ../../../skills/engineering/build_and_release/deploy_and_roll_back/SKILL.md
external: []
last_verified: 2026-12-11
---

# Deployment Strategies

> **In short:** A deployment strategy decides how much traffic sees new code and how fast you can undo it. Rolling updates replace instances gradually, blue-green swaps whole environments, and canary releases send a small share of traffic first. Feature flags separate deploying code from turning it on. Plan the way back before you go forward, and remember the database does not roll back with the code.

Google's SRE workbook states why this matters: in Google's experience, a majority of incidents are triggered by binary or configuration pushes.[^sre] Releasing is the riskiest routine thing a team does, so the way you do it is worth designing.

## The main strategies

| Strategy | How it works | Rollback | Cost and catch |
|---|---|---|---|
| Recreate | Stop the old version, start the new | Redeploy the old | Downtime between the two |
| Rolling | Replace instances a few at a time | Roll the replacement back the same way | Old and new run together for a while |
| Blue-green | Two full environments; switch traffic at once | Switch back | Doubles resources; shared state is the problem |
| Canary | Send a small share of traffic to the new version first | Route that share back | Needs traffic splitting and good monitoring |
| Feature flag | Ship the code off; turn it on later | Turn it off | Flags need managing |

**Recreate.** All existing pods are killed before new ones are created, in Kubernetes terms.[^k8s] It is simplest and allows for incompatible versions, at the price of downtime.

**Rolling.** Kubernetes Deployments use rolling updates by default and, by default, keep at least 75% of the desired pods available (25% max unavailable) and allow at most 125% (25% max surge). It will not kill old pods until enough new ones have come up.[^k8s] The consequence to design for: during the rollout both versions serve traffic at once, so they must tolerate each other's data and API calls.

**Blue-green.** Fowler's description: keep two production environments as identical as possible. One is live; you do the final testing in the other, then switch the router so all requests go to it. The idle one is a quick way back, since you switch the router again.[^bg] The hard part is state. He notes the issue of transactions that arrive while the new environment is live, and suggests feeding both environments, or running read-only for a while before the cut-over.[^bg] The SRE workbook adds the cost: you use twice as many resources.[^sre]

**Canary.** Fowler's definition: reduce risk by slowly rolling out the change to a small subset of users before making it available to everybody.[^canary] The SRE workbook defines canarying as a partial and time-limited deployment of a change and its evaluation, with the part that gets the change called the canary and the rest the control.[^sre] The point is that damage is proportional to exposure: with a 5% canary a defect that fails 20% of requests produces a 1% overall error rate, and conserves the error budget.[^sre] Selection can be random, internal users first, or by profile.[^canary]

A canary is only worth running if something decides whether it passed. Compare the canary to the control on the signals that matter (errors, latency, saturation; see [Observability](../infrastructure/observability.md) and [Reliability and SLOs](../infrastructure/reliability_and_slos.md)), set the thresholds before you start, and let a failing comparison stop the rollout automatically.

Choosing who is in the canary should be stable, so a user does not flip between versions on each request, and growing the percentage should only add users. A hash of a user ID does both:

<!-- check: run -->
```go
package main

import (
	"fmt"
	"hash/fnv"
)

// inCanary maps a user to a stable bucket in 0..99. The same user always
// gets the same answer, and raising percent only ever adds users.
func inCanary(userID string, percent uint32) bool {
	h := fnv.New32a()
	h.Write([]byte("release-2026-12:" + userID)) // salt per rollout
	return h.Sum32()%100 < percent
}

func main() {
	count := func(percent uint32) int {
		n := 0
		for i := 0; i < 10000; i++ {
			if inCanary(fmt.Sprintf("user-%d", i), percent) {
				n++
			}
		}
		return n
	}
	fmt.Println("same answer twice:", inCanary("user-42", 5) == inCanary("user-42", 5))

	grew := true
	for i := 0; i < 10000; i++ {
		id := fmt.Sprintf("user-%d", i)
		if inCanary(id, 5) && !inCanary(id, 25) {
			grew = false
		}
	}
	fmt.Println("5% canary is inside the 25% canary:", grew)
	fmt.Println("roughly 5%:", count(5) > 400 && count(5) < 600)
}
```

<!-- check: output -->
```text
same answer twice: true
5% canary is inside the 25% canary: true
roughly 5%: true
```

The salt changes with each rollout so the same unlucky users are not always first.

## Feature flags

A feature flag (toggle) lets you deploy code that is switched off and turn it on separately. Pete Hodgson's article on Martin Fowler's site sorts toggles into four categories: release toggles, experiment toggles, ops toggles and permissioning toggles.[^flags] Release toggles allow incomplete and untested code paths to ship to production as latent code that may never be turned on, which supports trunk-based development.[^flags] Ops toggles control operational behaviour; most are short-lived, but a few long-lived ones act as kill switches that let operators gracefully degrade non-vital features under load.[^flags]

The cost is management. Hodgson's advice is to treat flags as inventory with a carrying cost, to keep that inventory low, and to be proactive about removing flags no longer needed, for example by adding a removal task to the backlog when a flag is created.[^flags] A flag that is never removed leaves two code paths forever, and combinations multiply the testing needed.

Flags give the fastest rollback there is, since flipping one needs no deployment. They do not remove the need for the other strategies: the code behind the flag still ships.

## Rolling back, rolling forward

**Rollback** returns to the previous version. It is quick when the artifact still exists and nothing else changed. In Kubernetes, `kubectl rollout undo deployment/<name>` reverts a Deployment to the previous revision, using the old ReplicaSets the cluster keeps; `.spec.revisionHistoryLimit` controls how many are retained and defaults to 10, and setting it to 0 means the Deployment cannot roll back.[^k8s] Keep the previous artifact, and test that you can actually deploy it.

**Roll forward** ships a fix instead. It is the right choice when rolling back is not safe, for example after a data migration, or when the fix is small and fast. It requires a pipeline that is quick enough to be an emergency tool; see [Continuous Integration](continuous_integration.md).

Decide in advance which you will do, who decides, and how long you will wait. DORA's failed deployment recovery time measures this: the time to recover from a deployment that fails and needs immediate intervention.[^dora] See [Estimation and Delivery](../practices/estimation_and_delivery.md) and [Incident Response](../infrastructure/incident_response.md).

## The database

Code can be swapped quickly; data cannot. If the new version changes the schema, the old version may not run against it, which breaks both blue-green switch-back and rollback. The standard remedy is the *expand and contract* pattern: first add what the new version needs in a form the old one tolerates, deploy the new code, then remove the old structure in a later release. Each step can be rolled back on its own. See [Schema Migrations](../data/schema_migrations.md) and, for the general idea of changing a system in compatible steps, [Evolving Systems](../architecture/evolving_systems.md).

## Choosing

- **Small service, brief downtime acceptable:** recreate.
- **Stateless service behind a load balancer:** rolling, with readiness checks.
- **High stakes or hard-to-test behaviour:** canary with automatic comparison.
- **Need instant undo, can afford the double environment:** blue-green.
- **Risky behaviour change within a release:** put it behind a flag.

These combine. A common setup is a rolling update where new code arrives with its flag off, a canary check on the first slice, and a flag to enable the feature gradually.

## Traps

- **Untested rollback.** If you have never rolled back, you do not know that you can.
- **Incompatible versions running together.** Rolling and canary both mean two versions at once; check API and data compatibility both ways.
- **Health checks that lie.** A process that is up but not ready sends traffic to a broken instance.
- **No decision rule.** A canary with no pass or fail criteria is only a slow release.
- **Flag debt.** Dozens of stale flags make the code hard to reason about.
- **Config changes outside the pipeline.** Configuration pushes cause incidents too, so give them the same staged rollout as code.[^sre]

## References

[^sre]: Alec Warner and Štěpán Davidovič, with Alex Hidalgo, Betsy Beyer, Kyle Smith and Matt Duftler, *Canarying Releases*, chapter 16 of *The Site Reliability Workbook*, O'Reilly, 2018. https://sre.google/workbook/canarying-releases/ (accessed 2026-12-11).
[^k8s]: The Kubernetes Authors, *Deployments*, Kubernetes documentation. https://kubernetes.io/docs/concepts/workloads/controllers/deployment/ (accessed 2026-12-11).
[^bg]: Martin Fowler, *Blue Green Deployment*, 2010. https://martinfowler.com/bliki/BlueGreenDeployment.html (accessed 2026-12-11).
[^canary]: Danilo Sato, *Canary Release*, martinfowler.com, 2014. https://martinfowler.com/bliki/CanaryRelease.html (accessed 2026-12-11).
[^flags]: Pete Hodgson, *Feature Toggles (aka Feature Flags)*, martinfowler.com, 2017. https://martinfowler.com/articles/feature-toggles.html (accessed 2026-12-11).
[^dora]: Nathen Harvey, *DORA's software delivery performance metrics*, DORA. https://dora.dev/guides/dora-metrics/ (accessed 2026-12-11).
