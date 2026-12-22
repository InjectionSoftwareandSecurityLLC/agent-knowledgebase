---
title: The Go Memory Model and Data Races
summary: What a data race is in Go, what the memory model promises when you synchronize, which operations create ordering, and how to find races with the race detector.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/go/concurrency/SKILL.md
  - ../../../../skills/engineering/languages/go/testing/SKILL.md
external: []
last_verified: 2026-12-11
---

# The Go Memory Model and Data Races

> **In short:** If two goroutines touch the same variable and at least one writes, they must be ordered by a channel, a lock, an atomic operation or another synchronization step. Without that, the program has a data race: its behaviour is unreliable and, for maps, slices, strings and interfaces, can corrupt memory. Run tests with `-race`.

The Go memory model says when a read in one goroutine is guaranteed to see a write made in another. For most programs the working advice fits in one line, which the document itself gives: access that several goroutines share must be serialized, using channel operations or the primitives in `sync` and `sync/atomic`. Its next sentence is a warning: if you must read the rest to understand your program's behaviour, you are being too clever.[^mem] This article covers what a race is, the guarantees that make synchronized code safe, and the tools. The tools for goroutines themselves are in [Concurrency in Go](concurrency.md).

## What a data race is

A data race is a write to a memory location happening concurrently with another read or write to the same location, unless all the accesses involved are atomic accesses from `sync/atomic`.[^mem] Two things follow from the definition. Two concurrent reads are not a race.

What happens when one occurs is limited, but not benign:

- An implementation may react by reporting the race and ending the program.[^mem]
- Otherwise a read of a single word-sized or smaller location must see some value that was actually written, so most races have a limited set of outcomes. This puts Go closer to Java than to C, where a race makes the whole program undefined.[^mem]
- Values larger than a word, such as interface values, maps, slices and strings, are built from pairs like (pointer, length). A race there can produce inconsistent combinations, which "can in turn lead to arbitrary memory corruption".[^mem]

So there is no such thing as a harmless race on a map or a slice header.

## The guarantee

If a program has no data races, it behaves as if all its goroutines were multiplexed onto a single processor, with operations interleaved in some order. The memory model calls this DRF-SC.[^mem] The work, then, is to make the program race-free; after that, a simple model of interleaving is enough to reason about it.

Ordering comes from the *happens before* relation, built from the order of statements within one goroutine and from synchronizing operations between goroutines. The cases to know:[^mem]

| Operation | Ordering it creates |
|---|---|
| `go` statement | Synchronized before the new goroutine starts running |
| Channel send | Synchronized before the matching receive completes |
| Channel close | Synchronized before a receive that returns zero because of the close |
| Receive on an unbuffered channel | Synchronized before the matching send completes |
| `n`th `Unlock` of a mutex | Synchronized before the `n+1`th `Lock` returns |
| Atomic operation A observed by atomic operation B | A is synchronized before B |
| End of all `init` functions | Synchronized before `main.main` starts |

Note what is missing: a goroutine's *exit*. The model says the exit of a goroutine is not guaranteed to be synchronized before any event in the program, so its writes need a lock or channel communication to be observed.[^mem] Wait for it with a `WaitGroup` or a channel.

## Example: three safe patterns

This program publishes a value through a channel close, counts with an atomic, and swaps a pointer atomically. It is clean under `go run -race`.

<!-- check: run -->
```go
package main

import (
	"fmt"
	"sync"
	"sync/atomic"
)

type config struct{ name string }

func main() {
	// Publishing data through a channel: the send is synchronized before the
	// matching receive completes, so the reader sees the write to cfg.
	var cfg config
	ready := make(chan struct{})
	go func() {
		cfg.name = "production"
		close(ready)
	}()
	<-ready
	fmt.Println(cfg.name)

	// A counter shared by many goroutines: atomic operations are not a data race.
	var hits atomic.Int64
	var wg sync.WaitGroup
	for range 100 {
		wg.Go(func() { hits.Add(1) })
	}
	wg.Wait()
	fmt.Println(hits.Load())

	// A pointer swapped atomically lets readers see a whole value or the old one.
	var current atomic.Pointer[config]
	current.Store(&config{name: "v1"})
	current.Store(&config{name: "v2"})
	fmt.Println(current.Load().name)
}
```

<!-- check: output -->
```text
production
100
v2
```

The first use is the textbook case from the memory model: a write sequenced before a channel operation, which is synchronized before the receive.[^mem] The second shows that `sync/atomic` operations behave as though run in one sequentially consistent order,[^mem] which is why concurrent `Add` calls are not a race. The third replaces a whole value in one step, so readers see the old or the new configuration and never a half-built one.

## What the memory model rules out

The model's own example of "incorrect synchronization" is double-checked locking: a flag `done` set after the data, and readers that test `done` without synchronization. A reader can see the flag set and still see the old data, since observing one write doesn't imply observing others that came before it, so a program may print 2 then 0 in the model's `a = 1; b = 2` example.[^mem] The fix is to use the synchronization tool: `sync.Once`, a mutex, a channel or an atomic.

The model also restricts the compiler. A compiler must not introduce writes that didn't exist in the original program.[^mem] A race can't be excused by assuming the compiler will probably do the right thing.

## The race detector

The `-race` flag works with `go test`, `go run`, `go build` and `go install`, and a report gives stack traces for the conflicting accesses and for where the goroutines were created.[^race] It is a good habit to run the full test suite with `-race` in CI.

Know its limits:

- It only finds races that actually happen while it runs, so it can't see paths no test executes. The race detector article suggests running a `-race` binary under a realistic workload to cover gaps.[^race]
- It costs memory and time: for a typical program, memory use may rise by 5 to 10 times and execution time by 2 to 20 times.[^race]
- It is supported only on some platforms, a list given in the `go` command's documentation.[^cmdgo]
- A clean run is evidence, not proof.

The detector article's list of typical races includes a loop variable captured by goroutines (changed in Go 1.22 for modules on that version), an unprotected global map, an unprotected primitive variable such as a `bool` or `int`, and unsynchronised send and close on one channel.[^race]

## Choosing a fix

| Situation | Fix |
|---|---|
| A counter or flag read and written by many | `atomic.Int64`, `atomic.Bool` |
| A whole value replaced occasionally and read often | `atomic.Pointer[T]`, or `atomic.Value` |
| Several fields that must change together | `sync.Mutex` held by the struct |
| Data that moves from one goroutine to another | Send it on a channel and stop touching it |
| Many goroutines each write their own slot of a slice | Fine without locks if no two share a slot and a `WaitGroup` orders the final read |

`atomic.Int64` and its siblings must not be copied after first use.[^atomic] The package describes itself as "low-level" primitives for implementing synchronization algorithms, so reach for a mutex or channel first.[^atomic]

## References

[^mem]: The Go Authors, *The Go Memory Model*, version of June 6, 2022. https://go.dev/ref/mem (accessed 2026-12-11).
[^race]: The Go Authors, *Data Race Detector*. https://go.dev/doc/articles/race_detector (accessed 2026-12-11).
[^cmdgo]: The Go Authors, *go command*, build flags. https://pkg.go.dev/cmd/go (accessed 2026-12-11).
[^atomic]: The Go Authors, *Package atomic*, sync/atomic. https://pkg.go.dev/sync/atomic (accessed 2026-12-11).
