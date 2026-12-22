---
title: Resilience Patterns
summary: How to stop one failing dependency from taking down everything that calls it, using timeouts, bounded retries, circuit breakers, bulkheads, load shedding and graceful degradation, and where each one backfires.
sensitivity: public
skills:
  - ../../../skills/engineering/architecture/design_system/SKILL.md
external: []
last_verified: 2026-12-11
---

# Resilience Patterns

> **In short:** Resilience is designing for the failure of things you depend on. The goal is to contain a failure so that it stays small. Timeouts keep a slow call from holding resources forever. Bounded retries with jitter recover from brief faults without piling on. A circuit breaker stops calling something that is clearly down. A bulkhead keeps one consumer or dependency from exhausting shared resources. Load shedding and degraded responses keep an overloaded service doing some useful work. Each can make things worse if applied carelessly.

The enemy is the *cascading failure*. The Google SRE book defines it as a failure that grows over time as a result of positive feedback: a portion of the system fails, which raises the probability that other portions fail. Its example is a replica that fails from overload, increasing load on the remaining replicas and making them likelier to fail in turn.[^sre-cascade] The patterns below are ways of cutting that feedback loop.

Timeouts, retries and idempotency have their own page, [retries, idempotency and timeouts](../backend/retries_idempotency_and_timeouts.md), and shedding traffic at the edge is in [rate limiting and load shedding](../backend/rate_limiting_and_load_shedding.md). This page is about how the pieces fit together.

## The toolbox

| Pattern | What it does | Main risk |
|---|---|---|
| Timeout | Gives up on a call after a time budget | Too short: kills calls that would succeed. Too long: no protection |
| Retry with backoff and jitter | Repeats a call that failed for a transient reason | Multiplies load on a struggling service |
| Circuit breaker | Stops calling a dependency after repeated failures | Mis-tuned, it trips on noise or never trips |
| Bulkhead | Gives each consumer or dependency its own resource pool | Wasted capacity if pools are sized badly |
| Load shedding | Rejects some work to protect the rest | Rejecting the wrong work |
| Graceful degradation | Returns a cheaper, lower-quality answer | Fallback paths that are never exercised |

## Retries need discipline

The SRE book is direct: always use randomised exponential backoff when scheduling retries, because retries that are not spread across the window can make a small perturbation such as a network blip produce ripples that amplify themselves. It also says to limit retries per request and to consider a server-wide retry budget, with an example of allowing 60 retries per minute in a process and failing fast once the budget is spent.[^sre-cascade] The AWS Builders' Library article on timeouts, retries and backoff with jitter is the usual companion read.[^aws]

Retry at one layer only. If a client retries three times against a service that retries three times against a database, one failure becomes nine attempts.

## Circuit breaker

Fowler describes the idea, popularised by Michael Nygard's *Release It!*: wrap the protected call in an object that monitors failures; once failures reach a threshold the breaker trips, and further calls return an error immediately without making the protected call.[^breaker] He also describes a third, half-open state in which the breaker makes a trial call, resetting if it succeeds and restarting the timeout if not.[^breaker]

The point is to fail fast, which frees the caller's threads and gives the dependency room to recover. Below is a minimal breaker with an injected clock, so the demonstration is deterministic.

<!-- check: run -->
```go
package main

import (
	"errors"
	"fmt"
	"time"
)

var ErrOpen = errors.New("circuit open")

type Breaker struct {
	maxFailures int
	cooldown    time.Duration
	now         func() time.Time // injected so the demo is deterministic

	failures int
	openedAt time.Time
	open     bool
}

// Call runs fn unless the breaker is open. After the cooldown one trial call
// is let through (half-open): success closes the breaker, failure reopens it.
func (b *Breaker) Call(fn func() error) error {
	if b.open {
		if b.now().Sub(b.openedAt) < b.cooldown {
			return ErrOpen
		}
	}
	err := fn()
	if err != nil {
		b.failures++
		if b.open || b.failures >= b.maxFailures {
			b.open = true
			b.openedAt = b.now()
		}
		return err
	}
	b.failures, b.open = 0, false
	return nil
}

func main() {
	clock := time.Date(2026, 12, 11, 12, 0, 0, 0, time.UTC)
	b := &Breaker{maxFailures: 2, cooldown: 10 * time.Second, now: func() time.Time { return clock }}
	down := errors.New("supplier down")
	fail := func() error { return down }
	ok := func() error { return nil }

	fmt.Println(b.Call(fail))
	fmt.Println(b.Call(fail))
	fmt.Println(b.Call(ok)) // rejected without calling
	clock = clock.Add(11 * time.Second)
	fmt.Println(b.Call(ok)) // trial call succeeds, breaker closes
	fmt.Println(b.Call(ok))
}
```

<!-- check: output -->
```text
supplier down
supplier down
circuit open
<nil>
<nil>
```

This sketch is not safe for concurrent use. A real one guards its state with a mutex (see [Go concurrency](../languages/go/concurrency.md)) or uses a maintained library. Whatever you use, alert when a breaker trips; a breaker that silently turns a feature off is an outage nobody noticed.

## Bulkheads

The name comes from ship compartments. The Azure architecture guidance describes partitioning consumers or services into groups so that excessive load or failure in one does not affect the rest, for instance giving a caller a separate connection pool for each service it calls, so a failing service exhausts only its own pool.[^bulkhead] Partitions can use processes, thread pools or semaphores, services can be isolated in separate containers, and asynchronous services can use separate sets of queues.[^bulkhead]

Where it bites: a single shared worker pool or connection pool used for everything. One slow dependency fills the pool, and calls to healthy dependencies queue behind it. Separate pools per dependency, sized for what each needs, is the cheap fix.

## Load shedding and degradation

When demand exceeds capacity, doing everything slowly is worse than doing most things promptly. The SRE book describes load shedding as dropping a proportion of traffic as a server nears overload, so it avoids running out of memory, failing health checks or serving with extreme latency, while still doing as much useful work as it can; limiting queue length is one form.[^sre-cascade] Graceful degradation goes a step further by reducing the work per request, for instance by searching only a subset of the data.[^sre-cascade] A queue between a bursty producer and a steady consumer is another tool: it lets the service process at its own pace, and callers are not delayed when the service is down.[^queue]

Degradation only works if the fallback path is exercised. A code path that has never run in production is a guess.

## Health checks and startup

Processes are often slower to respond right after starting, and cold caches make that worse.[^sre-cascade] If a health check passes before the process can handle real load, a load balancer sends it a full share of traffic too early. Report ready only when the process can serve.

## Testing resilience

The SRE book calls testing under realistic overload "the most important exercise" for preventing server overload, because it is hard to predict which resource will be exhausted and how.[^sre-cascade] Inject failures (a slow dependency, a dropped connection) in a staging environment and watch what the callers do. See [reliability and SLOs](../infrastructure/reliability_and_slos.md) for deciding how much resilience a service needs.

## Common mistakes

- **Retrying everything.** Retry only idempotent operations, and only on transient errors.
- **No overall deadline.** Per-call timeouts add up; propagate one deadline for the whole request.
- **A breaker around a call with no fallback.** The breaker fails fast, but the caller still has to do something sensible with the failure.
- **Resilience that hides failure.** Degraded mode should be visible in metrics and alerts.

## Further reading

- Google SRE book, [*Addressing Cascading Failures*](https://sre.google/sre-book/addressing-cascading-failures/).
- Amazon Builders' Library, [*Timeouts, retries, and backoff with jitter*](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/).

## References

[^sre-cascade]: Mike Ulrich, *Addressing Cascading Failures*, in *Site Reliability Engineering*, Google and O'Reilly Media, 2017, sre.google. https://sre.google/sre-book/addressing-cascading-failures/ (accessed 2026-12-11).
[^aws]: Amazon Web Services, *Timeouts, retries, and backoff with jitter*, Amazon Builders' Library. https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/ (accessed 2026-12-11).
[^breaker]: Martin Fowler, *Circuit Breaker*, 2014. https://martinfowler.com/bliki/CircuitBreaker.html (accessed 2026-12-11).
[^bulkhead]: Microsoft, *Bulkhead pattern*, Azure Architecture Center. https://learn.microsoft.com/en-us/azure/architecture/patterns/bulkhead (accessed 2026-12-11).
[^queue]: Microsoft, *Queue-Based Load Leveling pattern*, Azure Architecture Center. https://learn.microsoft.com/en-us/azure/architecture/patterns/queue-based-load-leveling (accessed 2026-12-11).
