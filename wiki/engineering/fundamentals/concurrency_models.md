---
title: Concurrency Models
summary: "The handful of models for doing more than one thing at once — shared memory with locks, message passing and channels, actors, async event loops, and data parallelism — what each is good and bad at, and how Go, Python and C map onto them."
sensitivity: public
skills: []
external: []
last_verified: 2026-12-11
---

# Concurrency Models

> **In short:** Concurrency is structuring a program as independent activities; parallelism is running them at the same time on multiple cores. The same handful of models recur across languages: **shared memory with locks** (fast, and the easiest to get subtly wrong), **message passing / channels** (share by communicating, not by sharing), **actors** (isolated state, mailboxes), **async event loops** (one thread juggling many waits — great for I/O, useless for CPU), and **data parallelism** (the same operation over a big array). Pick by whether you're bound by I/O or CPU, and prefer the model that makes sharing explicit.

"Concurrency" and "parallelism" are not the same thing. Concurrency is a way of *structuring* a program as independently-progressing tasks; parallelism is actually executing more than one at once. A single-core machine can be concurrent (interleaving tasks) without being parallel. The model you choose is mostly about how those tasks share state, because shared mutable state is where concurrency bugs live.

## The models

**Shared memory with locks.** Threads share one address space and coordinate access to shared data with mutexes, condition variables and atomics. It is the lowest-level model and the fastest, but the hardest to keep correct: data races, deadlocks and forgotten unlocks. The discipline is to protect each piece of shared state with a known lock and keep critical sections small. This is the C model ([threads and atomics](../languages/c/threads_and_atomics.md)) and underlies the others.

**Message passing / channels.** Tasks don't share memory; they send messages. Go builds on this, following Hoare's CSP: the proverb is "[d]o not communicate by sharing memory; instead, share memory by communicating".[^go] A value is owned by one goroutine at a time and handed to another through a channel, which removes most races by construction. See [Go concurrency](../languages/go/concurrency.md).

**Actors.** Each actor has private state and a mailbox; it processes one message at a time and communicates only by sending messages to other actors. Because nothing is shared, there are no data races within the model; the costs are message-passing overhead and reasoning about asynchronous, out-of-order delivery. (Erlang/Elixir and Akka are the archetypes.)

**Async / event loop.** One thread runs an event loop that juggles many tasks, each of which yields at `await` points while waiting on I/O. It achieves high concurrency for I/O-bound work with no thread-per-connection cost — but a single CPU-bound task blocks the whole loop, and in CPython the GIL means threads don't run Python bytecode in parallel anyway ([Python concurrency](../languages/python/concurrency.md)). Use async for I/O; use processes (or a free-threaded build) for CPU.

**Data parallelism.** The same operation applied across a large dataset, split over cores or SIMD lanes (or a GPU). Different in character from the task models above: the parallelism is in the data, not in independent logic. Good for number-crunching; irrelevant for coordinating heterogeneous tasks.

## Choosing

| If your work is... | Reach for | Because |
|---|---|---|
| I/O-bound, many connections | Async event loop | Cheap concurrency while waiting; no thread per task |
| CPU-bound | Threads (true parallelism) or processes | Needs real cores; async won't help; mind the GIL in CPython |
| Coordinating independent tasks with handoff | Channels / message passing | Ownership moves with the message; fewer races |
| Isolated stateful entities | Actors | Private state, no shared memory |
| One operation over a big array | Data parallelism / SIMD / GPU | The parallelism is in the data |

Two rules cut across all of them:
- **Make sharing explicit and rare.** The models that scale in a team are the ones where you can see where state crosses a boundary (a channel, a message, an `await`) rather than the ones where any thread can touch anything.
- **Separate concurrency from parallelism in your head.** Structure the program as concurrent tasks first; let the runtime decide how many run in parallel. For the memory-visibility rules that make any shared-memory code correct, see [memory model and data races](../languages/go/memory_model_and_data_races.md).

## Footnotes

[^go]: Andrew Gerrand, *Share Memory By Communicating*, The Go Blog. https://go.dev/blog/codelab-share (accessed 2026-12-11).
