---
title: Performance and Profiling in Go
summary: "Measuring before optimising: benchmarks, pprof profiles, escape analysis and allocation counts, the garbage collector's two settings, and profile-guided optimization."
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/go/performance/SKILL.md
external: []
last_verified: 2026-12-11
---

# Performance and Profiling in Go

> **In short:** Measure first. A benchmark tells you how fast something is, a CPU profile tells you where the time goes, and a heap profile or an allocation count tells you where memory goes. In Go the allocation count is often the lever, because fewer allocations mean less garbage-collector work.

Go gives you the measuring tools in the standard toolchain: `go test -bench`, the `pprof` profiler, the compiler's escape-analysis report and the race detector. What to *do* about a slow program is mostly general engineering; this article covers the Go-specific parts.

## Benchmarks

A benchmark is a `BenchmarkXxx(b *testing.B)` function run by `go test -bench`. Since Go 1.24 the body is `for b.Loop() { ... }`: the function runs once per `-count`, so setup happens once, and the compiler is stopped from optimising away the call.[^go124] `-benchmem` adds allocation statistics.[^cmdgo]

A single number is noisy. Run each benchmark several times (`-count=10`) and compare before and after with `benchstat` from `golang.org/x/perf`, rather than comparing one run against another by eye. Don't benchmark on a laptop that is doing other work.

## Profiling with pprof

The diagnostics guide lists the profile types: CPU (where time is spent while running code), heap (allocation samples, for memory use and leaks), and others for goroutines, blocking and mutex contention.[^diag] It warns that tools can interfere with each other, for example precise memory profiling skews CPU profiles, so use them one at a time.[^diag]

Profiles of a benchmark need no code changes. The test flags write them:[^cmdgo]

```sh
go test -bench=Join -cpuprofile cpu.out -memprofile mem.out
go tool pprof -top cpu.out
```

For a running service, import `net/http/pprof` for its side effect and serve it. It registers handlers under `/debug/pprof/` on the default mux, and since Go 1.22 they accept only GET.[^pprof] The documentation's examples fetch profiles with `go tool pprof http://localhost:6060/debug/pprof/heap` or `.../profile?seconds=30`.[^pprof] Two cautions. The endpoints expose internal details, so bind them to localhost or an admin listener, never the public one (see [HTTP services in Go](http_services.md)). And profiling costs something: the Go guide says production profiling is safe but some profiles, such as CPU, add overhead you should measure first.[^diag]

Go 1.27 adds a `goroutineleak` profile to `runtime/pprof` and `net/http/pprof`, which reports goroutines blocked forever (see [Concurrency in Go](concurrency.md)).[^go127]

## Allocations and escape analysis

Where a variable lives, stack or heap, doesn't change what the program means, but it changes its cost. The FAQ says the compiler allocates a function's local variables in its stack frame when it can, and must use the garbage-collected heap when it can't prove the variable isn't referenced after the function returns; escape analysis recognises some cases where an address-taken variable can stay on the stack.[^faq] `go build -gcflags=-m` prints those decisions (`-m` prints optimization decisions; repeating it adds detail).[^compile]

```text
$ go build -gcflags=-m .
./main.go:8:9: &point{...} escapes to heap
./main.go:12:7: &point{...} does not escape
```

(Output trimmed to the relevant lines, from a program with two small functions: one returns `&point{1, 2}`, the other uses it locally.)

Allocation counts can be asserted in a test with `testing.AllocsPerRun`.[^testing] This makes a regression visible without reading profiles. The sample below checks that a local pointer doesn't allocate, that a returned one does, and that `strings.Builder` allocates less than repeated `+=`:

<!-- check: run -->
```go
package sample

import (
	"strings"
	"testing"
)

type point struct{ x, y int }

//go:noinline
func sumOnStack() int {
	p := &point{1, 2} // address taken, but it does not outlive the call
	return p.x + p.y
}

//go:noinline
func escapes() *point {
	return &point{1, 2} // returned, so it must live on the heap
}

var sink *point

func join(parts []string) string {
	var sb strings.Builder
	for _, p := range parts {
		sb.WriteString(p)
	}
	return sb.String()
}

func TestAllocations(t *testing.T) {
	if n := testing.AllocsPerRun(100, func() { _ = sumOnStack() }); n != 0 {
		t.Errorf("sumOnStack allocates %v times, want 0", n)
	}
	if n := testing.AllocsPerRun(100, func() { sink = escapes() }); n != 1 {
		t.Errorf("escapes allocates %v times, want 1", n)
	}

	parts := []string{"a", "b", "c", "d"}
	concat := testing.AllocsPerRun(100, func() {
		s := ""
		for _, p := range parts {
			s += p
		}
		_ = s
	})
	built := testing.AllocsPerRun(100, func() { _ = join(parts) })
	t.Logf("concat: %v allocs, builder: %v allocs", concat, built)
	if built >= concat {
		t.Errorf("Builder (%v) should allocate less than += (%v)", built, concat)
	}
}

func BenchmarkJoin(b *testing.B) {
	parts := []string{"a", "b", "c", "d"}
	for b.Loop() {
		join(parts)
	}
}
```

Common ways to cut allocations, each worth a benchmark before you adopt it:

- Preallocate with `make([]T, 0, n)` when `n` is known, so `append` doesn't regrow.
- Use `strings.Builder` rather than `+=` in loops.
- Avoid converting to `any` (interfaces) on hot paths.
- Reuse buffers, or use `sync.Pool` for temporary items, which the `sync` documentation describes as a way to amortize allocation overhead across clients.[^sync]

## The garbage collector

The GC has two knobs, from the Go GC guide. `GOGC` sets the trade-off between GC CPU and memory: the target heap size is the live heap plus (live heap plus GC roots) times `GOGC`/100.[^gc] `GOMEMLIMIT` (or `debug.SetMemoryLimit`) sets a soft limit on the total memory the runtime uses. It is soft on purpose: if the limit is set below what the program needs, the GC would run constantly, a failure the guide calls thrashing, so the runtime lets memory exceed the limit rather than stall.[^gc] The guide's example of where a limit fits is a program that is the only one using a fixed memory reservation, such as a container's limit.[^gc]

The collector itself has changed. The Green Tea collector, an experiment in Go 1.25, became the default in Go 1.26. Its release notes say it improves marking and scanning of small objects through better locality, and expect a 10 to 40 percent reduction in GC overhead for programs that rely heavily on the GC; `GOEXPERIMENT=nogreenteagc` turned it off in 1.26.[^go126] Go 1.27 adds size-specialized allocation routines for small objects, expected to improve real allocation-heavy programs by about 1 percent.[^go127] Treat both as background: the numbers are release-note estimates for their test programs, not promises for yours.

The runtime also adapts to its environment: since Go 1.25 the default `GOMAXPROCS` follows a container's CPU limit.[^go125]

## Profile-guided optimization

PGO feeds a CPU profile from a representative run back into the compiler. The standard approach is to put the profile in the main package's directory as `default.pgo`; `go build` detects it automatically (`-pgo=auto` is the default, `-pgo=off` disables it).[^pgo] The PGO documentation reports that, as of Go 1.22, benchmarks of representative programs improved by around 2 to 14 percent, and warns that an unrepresentative profile gives little or no improvement. It suggests collecting profiles from production and merging several with `go tool pprof -proto a.pprof b.pprof > merged.pprof`.[^pgo]

## A working order

1. Write a benchmark of the real operation, with realistic input.
2. Profile it. Fix the biggest cost, not the one you suspected.
3. Re-measure with several runs. Keep the change only if the numbers move.
4. Add an allocation assertion if the improvement was about allocations.

## References

[^go124]: The Go Authors, *Go 1.24 Release Notes*, 2025. https://go.dev/doc/go1.24 (accessed 2026-12-11).
[^cmdgo]: The Go Authors, *go command*, Testing flags. https://pkg.go.dev/cmd/go (accessed 2026-12-11).
[^diag]: The Go Authors, *Diagnostics*. https://go.dev/doc/diagnostics (accessed 2026-12-11).
[^pprof]: The Go Authors, *Package pprof*, net/http/pprof. https://pkg.go.dev/net/http/pprof (accessed 2026-12-11).
[^go127]: The Go Authors, *Go 1.27 Release Notes*, 2026. https://go.dev/doc/go1.27 (accessed 2026-12-11).
[^faq]: The Go Authors, *Go FAQ*, How do I know whether a variable is allocated on the heap or the stack? https://go.dev/doc/faq (accessed 2026-12-11).
[^compile]: The Go Authors, *compile command*. https://pkg.go.dev/cmd/compile (accessed 2026-12-11).
[^testing]: The Go Authors, *Package testing*, AllocsPerRun. https://pkg.go.dev/testing (accessed 2026-12-11).
[^sync]: The Go Authors, *Package sync*, Pool. https://pkg.go.dev/sync (accessed 2026-12-11).
[^gc]: The Go Authors, *A Guide to the Go Garbage Collector*. https://go.dev/doc/gc-guide (accessed 2026-12-11).
[^go126]: The Go Authors, *Go 1.26 Release Notes*, 2026. https://go.dev/doc/go1.26 (accessed 2026-12-11).
[^go125]: The Go Authors, *Go 1.25 Release Notes*, 2025. https://go.dev/doc/go1.25 (accessed 2026-12-11).
[^pgo]: The Go Authors, *Profile-guided optimization*. https://go.dev/doc/pgo (accessed 2026-12-11).
