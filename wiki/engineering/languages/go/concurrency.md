---
title: Concurrency in Go
summary: "Goroutines, channels, select, context, the sync package and errgroup: how each behaves, how goroutines leak, and how to choose between a channel and a mutex."
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/go/concurrency/SKILL.md
external: []
last_verified: 2026-12-11
---

# Concurrency in Go

> **In short:** Start work with `go`, give every goroutine a way to finish, and pass a `context.Context` so callers can cancel it. Use channels to hand data over and a mutex to protect state that several goroutines touch. A goroutine nobody can stop is a leak.

Go builds concurrency into the language: the `go` statement starts a function call in its own goroutine, and channels and `select` let goroutines talk to each other. The standard library adds `sync` for locks and counters, and `context` for cancellation. Data races, the bugs that come from getting this wrong, are covered in [Memory model and data races](memory_model_and_data_races.md).

## Goroutines

A `go` statement starts a function call running concurrently with the rest of the program.[^spec-go] When `main` returns the program exits, and it does not wait for other goroutines.[^spec-main] So a program that starts work and returns has quietly thrown the work away.

Since Go 1.22, each iteration of a `for` loop has its own copy of the loop variable, so `go func() { use(i) }()` inside a loop no longer shares one `i`.[^go122] The change applies only to packages in modules that declare `go 1.22` or later in `go.mod`.[^loopvar]

`sync.WaitGroup` waits for a set of goroutines. Go 1.25 added `WaitGroup.Go`, which does the `Add` and `Done` for you, and the documentation tells callers to prefer it.[^sync][^go125]

<!-- check: run -->
```go
package main

import (
	"fmt"
	"sort"
	"sync"
)

func main() {
	var (
		wg      sync.WaitGroup
		mu      sync.Mutex // guards squares
		squares []int
	)
	for i := range 5 {
		wg.Go(func() {
			mu.Lock()
			defer mu.Unlock()
			squares = append(squares, i*i)
		})
	}
	wg.Wait()
	sort.Ints(squares)
	fmt.Println(squares)
}
```

<!-- check: output -->
```text
[0 1 4 9 16]
```

The goroutines finish in any order, so the result is sorted before printing. Running this with `go run -race` reports nothing, because the mutex covers the only shared write.

## Channels

A channel carries values between goroutines. An unbuffered channel completes a send only when a receiver is ready; a buffered one lets a send proceed while there is room in the buffer.[^spec-chan] The rules that cause the most trouble:

| Operation | Result |
|---|---|
| Send on a nil channel | Blocks forever[^spec-send] |
| Receive from a nil channel | Blocks forever[^spec-recv] |
| Send on a closed channel | Panics[^spec-send] |
| Close a closed or nil channel | Panics[^spec-close] |
| Receive from a closed channel | Always proceeds (a zero value once the buffer is empty)[^spec-recv] |

The `close` documentation says it should be executed only by the sender, and a receiver closing a channel that senders still use is how the send-on-closed panic happens.[^builtin] Closing is also a broadcast: every receiver wakes. The Go blog's pipeline article uses exactly that to stop many senders at once, by closing a shared "done" channel.[^pipelines]

Effective Go reduces the design advice to a slogan: "Do not communicate by sharing memory; instead, share memory by communicating."[^effective] It is a guide, not a ban on mutexes (see below).

## select

`select` waits on several channel operations. If more than one can proceed, one is chosen by uniform pseudo-random selection; if none can and there is a `default`, the default runs; with no `default` it blocks.[^spec-select] Two consequences:

- Don't rely on the order of cases for priority. If one case must win, check it first in a separate `select` with a `default`.
- A `default` turns the statement into a poll. Inside a `for` loop with no other blocking, that is a busy loop.

Setting a channel variable to `nil` disables its case, since a nil channel never proceeds.[^spec-recv] That is the usual way to stop reading from a channel that has closed while still reading from another.

## Context: cancellation and deadlines

A `context.Context` carries a cancellation signal, a deadline and request-scoped values across API boundaries. When a context is canceled, every context derived from it is canceled too.[^context] The documented conventions are:

- Pass the context as the first parameter, named `ctx`, and don't store it in a struct.[^context]
- Always call the `CancelFunc` that `WithCancel`, `WithTimeout` or `WithDeadline` returns. Failing to leaks the child until the parent is canceled, and `go vet` checks that every path calls it.[^context]
- Use context values only for request-scoped data that crosses processes and APIs, not for optional parameters.[^context]
- `context.WithCancelCause` lets the canceller record why, and `context.Cause(ctx)` reads it back.[^context] `WithoutCancel` keeps the values but drops the cancellation, for work that must outlive the request.[^context]

Receiving the cancellation is the other half: a goroutine that blocks must `select` on `ctx.Done()` alongside whatever it waits for.

<!-- check: run -->
```go
package main

import (
	"context"
	"errors"
	"fmt"
	"time"
)

func slowWork(ctx context.Context, out chan<- string) error {
	select {
	case <-time.After(2 * time.Second):
		out <- "finished"
		return nil
	case <-ctx.Done():
		return ctx.Err()
	}
}

func main() {
	ctx, cancel := context.WithTimeout(context.Background(), 50*time.Millisecond)
	defer cancel()

	out := make(chan string, 1)
	err := slowWork(ctx, out)
	fmt.Println(err)
	fmt.Println(errors.Is(err, context.DeadlineExceeded))
}
```

<!-- check: output -->
```text
context deadline exceeded
true
```

## Leaks

A goroutine that can never proceed stays in memory for the life of the program, along with whatever its stack references.[^pipelines] The common causes are a send nobody receives, a receive on a channel nobody closes, and a lock never released. The pipeline article's example is a sender blocked after the consumer stopped reading.[^pipelines]

The fix is to give every goroutine an exit that the caller controls: a `ctx.Done()` case, a closed "done" channel, or a channel the goroutine ranges over and the owner closes. The pipeline article shows a buffer sized to the number of values as a way to unblock senders, then calls it fragile, because it breaks when the number of values changes.[^pipelines]

Go 1.27 can help find leaks. Its runtime reports a goroutine as leaked when it is blocked on a channel, `sync.Mutex`, `sync.Cond` or similar that no runnable goroutine can reach, and a new `goroutineleak` profile lists them, served at `/debug/pprof/goroutineleak` by `net/http/pprof`.[^go127] The release notes caution that it cannot catch every case, such as primitives reachable from global variables.[^go127] It was an experiment (`GOEXPERIMENT=goroutineleakprofile`) in Go 1.26.[^go126]

## Mutex or channel?

Both are normal Go. A rough guide, which is a judgement rather than a rule:

| Situation | Reach for |
|---|---|
| Passing ownership of data, or a stream of results | Channel |
| Signalling "done" or "stop" | Closed channel or context |
| A struct's fields read and written from several goroutines | `sync.Mutex` in the struct |
| A cache that is mostly read | `sync.RWMutex`, after measuring |
| A value computed once, on first use | `sync.OnceValue` |

The `sync` documentation lists a few traps worth knowing:[^sync]

- A `Mutex`, `WaitGroup`, `Once`, `Cond` or `Pool` must not be copied after first use. Embedding the mutex in a struct and passing the struct by value copies it. The `copylocks` check in `go vet` reports locks passed by value.[^vet]
- `RWMutex` forbids recursive read locking: once a writer has called `Lock`, new `RLock` calls block until it has finished, so a goroutine that takes a second read lock while holding one can deadlock. A read lock can't be upgraded to a write lock.
- When a `WaitGroup` is reused, new `Add` calls (or `Go` calls) must happen after all earlier `Wait` calls return.
- `sync.Map` is for two cases: a key written once and read many times, or goroutines working on disjoint keys. Otherwise a plain map with a mutex is usually clearer.
- A `Cond` is waited on in a loop, because the condition may not hold when `Wait` returns.

The usual layout is a mutex beside the fields it guards, locked with a deferred unlock, with a comment naming what it guards.

## Bounded work with errgroup

Starting a goroutine per item is fine for ten items and a problem for ten million. `golang.org/x/sync/errgroup` runs functions that return errors, cancels a shared context at the first failure, returns that first error from `Wait`, and with `SetLimit(n)` caps how many run at once, making `Go` block until there is room.[^errgroup]

<!-- check: skip: needs golang.org/x/sync, which is outside the standard library -->
```go
g, ctx := errgroup.WithContext(ctx)
g.SetLimit(8)
for _, u := range urls {
	g.Go(func() error { return fetch(ctx, u) })
}
if err := g.Wait(); err != nil {
	return err
}
```

`SetLimit` must not be changed while goroutines are active, and `TryGo` starts a function only if the group is below its limit.[^errgroup]

## Timers and GOMAXPROCS

Two version changes affect concurrent code. Since Go 1.23 the garbage collector can reclaim unreferenced, unstopped timers, so `time.After` in a loop no longer needs the old `NewTimer`-and-`Stop` workaround.[^time] Since Go 1.25 the default `GOMAXPROCS` respects a container's CPU limit and is updated while the program runs.[^go125]

## Further reading

- Sameer Ajmani, [*Go Concurrency Patterns: Pipelines and cancellation*](https://go.dev/blog/pipelines): fan-out, fan-in and cancelling a pipeline.
- The Go Authors, [*Package context*](https://pkg.go.dev/context).

## References

[^spec-go]: The Go Authors, *The Go Programming Language Specification*, Go statements. https://go.dev/ref/spec (accessed 2026-12-11).
[^spec-main]: The Go Authors, *The Go Programming Language Specification*, Program execution. https://go.dev/ref/spec (accessed 2026-12-11).
[^go122]: The Go Authors, *Go 1.22 Release Notes*, 2024. https://go.dev/doc/go1.22 (accessed 2026-12-11).
[^sync]: The Go Authors, *Package sync*. https://pkg.go.dev/sync (accessed 2026-12-11).
[^go125]: The Go Authors, *Go 1.25 Release Notes*, 2025. https://go.dev/doc/go1.25 (accessed 2026-12-11).
[^spec-chan]: The Go Authors, *The Go Programming Language Specification*, Channel types and Send statements. https://go.dev/ref/spec (accessed 2026-12-11).
[^spec-send]: The Go Authors, *The Go Programming Language Specification*, Send statements. https://go.dev/ref/spec (accessed 2026-12-11).
[^spec-recv]: The Go Authors, *The Go Programming Language Specification*, Receive operator. https://go.dev/ref/spec (accessed 2026-12-11).
[^spec-close]: The Go Authors, *The Go Programming Language Specification*, Close. https://go.dev/ref/spec (accessed 2026-12-11).
[^pipelines]: Sameer Ajmani, *Go Concurrency Patterns: Pipelines and cancellation*, The Go Blog, 2014. https://go.dev/blog/pipelines (accessed 2026-12-11).
[^effective]: The Go Authors, *Effective Go*, Share by communicating. https://go.dev/doc/effective_go (accessed 2026-12-11).
[^spec-select]: The Go Authors, *The Go Programming Language Specification*, Select statements. https://go.dev/ref/spec (accessed 2026-12-11).
[^context]: The Go Authors, *Package context*. https://pkg.go.dev/context (accessed 2026-12-11).
[^go127]: The Go Authors, *Go 1.27 Release Notes*, Goroutine leak profile. https://go.dev/doc/go1.27 (accessed 2026-12-11).
[^go126]: The Go Authors, *Go 1.26 Release Notes*, 2026. https://go.dev/doc/go1.26 (accessed 2026-12-11).
[^builtin]: The Go Authors, *Package builtin*, close. https://pkg.go.dev/builtin#close (accessed 2026-12-11).
[^loopvar]: David Chase and Russ Cox, *Fixing For Loops in Go 1.22*, The Go Blog, 2023. https://go.dev/blog/loopvar-preview (accessed 2026-12-11).
[^vet]: The Go Authors, *vet command*. https://pkg.go.dev/cmd/vet (accessed 2026-12-11).
[^errgroup]: The Go Authors, *Package errgroup*, golang.org/x/sync. https://pkg.go.dev/golang.org/x/sync/errgroup (accessed 2026-12-11).
[^time]: The Go Authors, *Package time*, After. https://pkg.go.dev/time#After (accessed 2026-12-11).
