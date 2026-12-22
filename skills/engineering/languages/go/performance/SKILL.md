---
name: performance
description: >
  Find and fix performance problems in Go: benchmarks, pprof, allocation
  counts, GC settings and PGO. Use when a Go program is slow, uses too much
  memory, or a change claims to be faster.
sensitivity: public
wiki:
  - ../../../../../wiki/engineering/languages/go/performance_and_profiling.md
external: []
---

# Go Performance Work

**Use this when:** a Go program is slow or large, or someone proposes an optimisation.

## Rules
- **No optimisation without a measurement** before and after, from the same machine, under the same load.
- **Benchmark the real operation** with realistic input, using `for b.Loop()` (Go 1.24+) and `-benchmem`.
- **Run each benchmark at least 10 times** (`-count=10`) and compare with `benchstat`; a single run decides nothing.
- **Profile before changing code.** Fix the largest cost the profile shows, not the one guessed.
- **One tool at a time:** CPU, heap and block profiles disturb each other.
- **pprof endpoints are never on a public listener.** Bind them to localhost or an admin port.
- **Don't trade clarity for a gain nobody measured.** Keep a change only if the numbers moved.
- **Pin an allocation fix with a test** using `testing.AllocsPerRun`.

## Steps
1. Write or find the benchmark: `go test -run '^$' -bench=Name -benchmem -count=10 ./pkg | tee old.txt`.
2. Profile: `go test -run '^$' -bench=Name -cpuprofile cpu.out -memprofile mem.out ./pkg`, then `go tool pprof -top cpu.out` and `go tool pprof -sample_index=alloc_space -top mem.out`.
3. For a running service: `import _ "net/http/pprof"` on an admin listener, then `go tool pprof http://localhost:6060/debug/pprof/profile?seconds=30`.
4. See why something allocates: `go build -gcflags=-m ./pkg 2>&1 | grep -n 'escapes to heap'`.
5. Change one thing, re-run step 1 into `new.txt`, and run `benchstat old.txt new.txt`.
6. Race and correctness checks still pass: `go test -race ./...`.

## Decisions
- If allocations dominate → preallocate slices and maps with known sizes, `strings.Builder` in loops, fewer `any` conversions, then `sync.Pool` last.
- If memory grows in a container → set `GOMEMLIMIT` below the container limit and keep `GOGC` at its default first.
- If the service has a stable hot path in production → collect CPU profiles from it, merge them, commit `default.pgo` in the main package directory, and measure the build with and without (`-pgo=off`).
- If goroutines pile up (Go 1.27+) → fetch `/debug/pprof/goroutineleak`.
- If the cause is the database or network → profile there; this skill stops at the process boundary.
- If unsure → grill the maintainer.
