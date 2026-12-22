---
name: concurrency
description: >
  Rules for writing and reviewing concurrent Go: goroutine lifetimes, channels,
  context, mutexes, errgroup, and race checks. Use when code starts a
  goroutine, shares state between goroutines, or waits on a channel.
sensitivity: public
wiki:
  - ../../../../../wiki/engineering/languages/go/concurrency.md
  - ../../../../../wiki/engineering/languages/go/memory_model_and_data_races.md
external: []
---

# Concurrent Go

**Use this when:** writing, changing or reviewing any Go that uses `go`, channels, `sync` or `context`.

## Rules
- **Every goroutine has a stated exit:** a `ctx.Done()` case, a channel its owner closes, or a `WaitGroup` the caller waits on. If you can't say how it ends, don't start it.
- **`main` waiting is not optional:** the program exits when `main` returns, whatever else is running.
- **Context first:** a function that blocks takes `ctx context.Context` as its first parameter and selects on `ctx.Done()`. Never store a context in a struct.
- **Always call the `cancel` that `WithCancel`, `WithTimeout` or `WithDeadline` returns,** with `defer cancel()` on the next line.
- **Only the sender closes a channel,** and only to say "no more values". Never close from the receiving side.
- **Shared state lives in a struct with its mutex,** declared just above the fields it guards, with a comment saying what it guards. Lock with `defer mu.Unlock()`.
- **Never copy a struct holding a mutex, `WaitGroup` or `Once`;** pass a pointer.
- **No recursive `RLock`,** and no upgrading a read lock to a write lock.
- **Panics don't cross goroutines:** a goroutine that may panic recovers inside itself.
- **Bound fan-out:** no goroutine per unbounded input item. Use `errgroup` with `SetLimit(n)` or a worker pool of fixed size.
- **Prefer `wg.Go(func() {...})`** (Go 1.25+) over `Add` and `Done` by hand.
- **Tests run with `-race`.**

## Steps
1. Decide who owns each piece of data: one goroutine (pass it over a channel) or shared (mutex or atomic).
2. For several tasks that can fail, `g, ctx := errgroup.WithContext(ctx)`, `g.SetLimit(n)`, `g.Go(...)`, then `return g.Wait()`.
3. Write a test with `go test -race -count=1 ./...`; for code that waits on time, use `testing/synctest`.
4. On Go 1.27, check long-running services with the `goroutineleak` profile at `/debug/pprof/goroutineleak`.

## Decisions
- If goroutines hand data to each other → channel. If they update one structure → mutex. If one counter or flag → `sync/atomic`.
- If a value is built once on first use → `sync.OnceValue`.
- If a map is shared and mostly read → mutex with a plain map first; `sync.Map` only after measuring, and only for write-once or disjoint-key use.
- If a loop closure uses the loop variable and `go.mod` says below 1.22 → copy it first, or raise the Go version.
- If a `select` needs priority between cases → check the priority one first in its own `select` with a `default`.
- If unsure → grill the maintainer.
