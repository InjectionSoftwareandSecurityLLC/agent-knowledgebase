---
name: measure_performance
description: >
  Measure and improve the speed of code without guessing: set a target,
  benchmark, profile, change one thing, compare. Use whenever something is
  slow, or before any change made "for performance".
sensitivity: public
wiki:
  - ../../../../wiki/engineering/practices/performance_engineering.md
external: []
---

# Measure Performance

**Use this when:** code or a service is reported slow, or a change is justified by speed. Scope: universal; Go and Python commands shown, the method is the same elsewhere.

## Rules
- **No optimisation without a number.** Write down the metric, the workload and the target first (for example "p99 under 300 ms at 200 requests per second").
- **Report percentiles, not averages:** p50, p95, p99, with throughput and error rate beside them.
- **Profile before changing code.** Optimise only what the profile shows dominates.
- **Change one thing, then re-measure** on the same workload and machine.
- **Compare benchmark sets with statistics.** Run each benchmark at least 10 times and compare with `benchstat`; do not compare single runs.
- **Correct first.** The test suite must pass before and after.
- **Keep a change only if it beats the noise** and the target needs it. Record before and after numbers in the commit message.
- **Never benchmark with other work running** on the machine.

## Steps
1. Set the target and workload (inputs of realistic size, not toy data).
2. Baseline, Go: `go test -bench=. -benchmem -count=10 ./pkg > old.txt`.
3. Baseline, Python snippets: `python -m timeit "<stmt>"`, or `min(timeit.repeat(...))`. Use the minimum of several repeats.
4. Find where time goes.
   - Go CPU and memory: `go test -bench=. -cpuprofile cpu.out -memprofile mem.out`, then `go tool pprof -top cpu.out`.
   - Python 3.15 whole program: `python -m profiling.tracing -o out.prof script.py`, or sampling: `python -m profiling.sampling run script.py`.
   - A server or host: for each resource check utilization, saturation and errors (USE).
5. Change one thing, aiming first at the algorithm or the amount of work (index, batching, cache, fewer round trips).
6. Re-run step 2 or 3, saving to `new.txt`. Go: `go run golang.org/x/perf/cmd/benchstat@latest old.txt new.txt`.
7. Keep or revert. Repeat from step 4 until the target is met, then stop.

## Decisions
- If the profile is flat (no dominant cost) → the design, not a hot spot, is the limit; propose a design change instead of micro-tuning.
- If the time is in a database or remote call → fix the query or call (see the data and backend pages), not the caller's loop.
- If the benchmark changes by less than benchstat's reported noise → treat it as no change.
- If a gain costs readability and the target is already met → revert it.
- If the slow case is rare or only in production → collect latency histograms there first; do not guess from a laptop.
- If unsure → grill the maintainer.
