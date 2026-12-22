---
title: Performance Engineering
summary: "How to make software faster without guessing: set a target, measure the right thing, find the bottleneck, change one thing, and measure again, with the traps of averages and noisy benchmarks."
sensitivity: public
skills:
  - ../../../skills/engineering/practices/measure_performance/SKILL.md
external: []
last_verified: 2026-12-11
---

# Performance Engineering

> **In short:** Decide what "fast enough" means for a user, measure it, find what limits it, change one thing, and measure again. Most intuition about where time goes is wrong, and averages hide the slow requests that users notice.

Performance work goes wrong in a predictable way: someone guesses a hot spot, rewrites it, and the program is no faster, or only faster in a benchmark that does not look like real use. The cure is to treat it as an experiment with a question, a measurement, and a result.

## Start with a target

"Faster" is not a goal. A goal names a metric, a workload and a threshold: *the search endpoint answers in under 300 ms for 99% of requests at 200 requests per second*. Without one you cannot tell when to stop, and you will keep trading readability for gains nobody will notice. Reliability work uses the same idea; see [Reliability and SLOs](../infrastructure/reliability_and_slos.md).

## Measure the right thing

An average is the wrong summary for latency. Google's SRE book gives an example: a service with an average latency of 100 ms at 1,000 requests per second can easily have 1% of requests taking 5 seconds. If users depend on several such services to render a page, the 99th percentile of one backend can become the median response of the frontend.[^tail] The book's advice for seeing this is to collect counts of requests bucketed by latency, which makes a histogram, instead of only means.[^tail]

So report percentiles (p50, p95, p99), and keep throughput, latency and error rate together: a change that doubles throughput by dropping requests is not an improvement. [Observability](../infrastructure/observability.md) covers how to collect these in production.

## Find the bottleneck

Brendan Gregg's USE method gives a checklist for the system level: for every resource, check utilization, saturation and errors.[^use] He defines utilization as the average time the resource was busy servicing work, saturation as the degree to which it has extra work it cannot service, often queued, and errors as a count of error events.[^use] It is meant to be used early to find systemic bottlenecks, such as a CPU at 100% or a disk queue that is always full.[^use]

Inside the program, use a profiler, not a hunch. A profiler samples where time or memory goes, so you optimise the part that matters. The language pages cover tools: [Go Performance and Profiling](../languages/go/performance_and_profiling.md) and [Python Performance and Profiling](../languages/python/performance_and_profiling.md). In Python 3.15 the documentation points to `profiling.sampling` for production debugging and `profiling.tracing` for development and testing (`cProfile` remains as an alias for the latter), and `timeit` times small snippets.[^profile][^timeit]

Look at the big shape first. An algorithm that grows quadratically with input will beat any micro-optimisation of a linear one; see [Algorithmic Complexity](../fundamentals/algorithmic_complexity.md). Typical large wins are doing less work (a better algorithm or index), doing it fewer times (caching, batching, avoiding N+1 queries), and doing it concurrently where the work is independent.

## Benchmark carefully

A micro-benchmark answers one narrow question. It is easy to measure something other than what you meant.

- **Warm-up and noise.** The Python docs explain that variation in `timeit` results is typically caused by other processes interfering with your timing, not by Python being slow or fast, so the minimum of several repeats is the number to look at.[^timeit]
- **Statistics, not one run.** The Go team's `benchstat` tool compares sets of benchmark results and reports whether a difference is statistically significant. Its documentation says each benchmark should be run at least 10 times to gather a statistically significant sample.[^benchstat]
- **Use the harness.** Go's `testing` package runs the benchmark loop for you. In a `for b.Loop()` loop, setup is excluded from the timing and the compiler is prevented from optimising away the loop body.[^testing] Do not hand-roll a loop with a wall clock.
- **Represent real input.** A benchmark on tiny data tells you nothing about behaviour on real data, where caches, memory and I/O dominate. See [Memory Hierarchy and Caches](../fundamentals/memory_hierarchy_and_caches.md).

Here is a comparison written the careful way, using the minimum of several repeats:

<!-- check: run -->
```python
import timeit

items = list(range(5_000))
as_set = set(items)
needle = 4_999  # worst case for the list: the last element

list_time = min(timeit.repeat(lambda: needle in items, number=2_000, repeat=5))
set_time = min(timeit.repeat(lambda: needle in as_set, number=2_000, repeat=5))

print("set lookup faster:", set_time < list_time)
```

<!-- check: output -->
```text
set lookup faster: True
```

The output is a yes or no on purpose. Absolute times differ per machine and per run; the useful result is the comparison, taken from a design where the gap is large.

## The loop

1. State the target and the workload.
2. Measure a baseline, and record the environment (hardware, versions, data size).
3. Find the dominant cost with a profiler or the USE checklist.
4. Change one thing.
5. Measure again against the same workload. Keep the change only if it helped by more than the noise.
6. Stop when the target is met.

## Traps

- **Optimising before it works.** Correct first, then fast, and only where the numbers say so.
- **Optimising what you can see.** The slowest function in the code you wrote may be called once.
- **Benchmarking in a different environment.** Laptop results differ from a loaded production host. Confirm in a realistic environment.
- **Changing several things.** You will not know which one helped, and one may have hurt.
- **Trading away clarity for noise-level gains.** Each micro-optimisation costs future readers. Take it only when the profile justifies it.
- **Ignoring tail latency and variance.** A change that lowers the median and raises p99 can be a regression.
- **Measuring the wrong layer.** Slow responses are often a database query or a remote call, not your code. See [Indexes and Query Plans](../data/indexes_and_query_plans.md).

## References

[^tail]: Rob Ewaschuk (edited by Betsy Beyer), *Monitoring Distributed Systems*, section "Worrying About Your Tail", in *Site Reliability Engineering*, O'Reilly, 2016. https://sre.google/sre-book/monitoring-distributed-systems/ (accessed 2026-12-11).
[^use]: Brendan Gregg, *The USE Method*. https://www.brendangregg.com/usemethod.html (accessed 2026-12-11).
[^profile]: The Python Software Foundation, *The Python Profilers*, Python 3.15 documentation. https://docs.python.org/3/library/profile.html (accessed 2026-12-11).
[^timeit]: The Python Software Foundation, *timeit: Measure execution time of small code snippets*, Python 3.15 documentation. https://docs.python.org/3/library/timeit.html (accessed 2026-12-11).
[^benchstat]: The Go Authors, *benchstat command*, golang.org/x/perf. https://pkg.go.dev/golang.org/x/perf/cmd/benchstat (accessed 2026-12-11).
[^testing]: The Go Authors, *Package testing*, section Benchmarks. https://pkg.go.dev/testing#hdr-Benchmarks (accessed 2026-12-11).
