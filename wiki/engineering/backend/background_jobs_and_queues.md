---
title: Background Jobs and Queues
summary: How to move slow work out of the request path with a queue, and the delivery, ordering and retry guarantees you must design for.
sensitivity: public
skills:
  - ../../../skills/engineering/backend/background_jobs/SKILL.md
external: []
last_verified: 2026-12-11
---

# Background Jobs and Queues

> **In short:** Work that is slow, external, or can wait — sending email, resizing an image, calling a third party, generating a report — should not happen inside the HTTP request. Hand it to a queue and let a separate worker do it. That makes requests fast and the work retryable, but it forces you to design for real guarantees: messages arrive *at least once* (so handlers must be idempotent), ordering is rarely guaranteed, and failures need a dead-letter path rather than an infinite retry.

Doing slow work in the request means the user waits and a failure fails the request. Moving it to a background job decouples the two: the request enqueues a message and returns immediately; a worker processes it later.

## When to use a queue

- **Slow work:** anything that would make the request noticeably slow — media processing, large exports, aggregations.
- **External calls:** sending email or SMS, calling a third-party API — slow and failure-prone, so retry off the request path.
- **Work that can be deferred or smoothed:** a spike of uploads processed at a steady rate the workers can handle (the queue absorbs the burst).
- **Scheduled work:** nightly reports, cleanups, reminders.

If the user needs the result *now* to continue, it isn't background work. If they can be told "we're on it" and notified later, it is.

## The guarantees you must design for

A queue is not a function call; its delivery semantics shape your handler.

- **At-least-once delivery is the norm.** Most queues guarantee a message is delivered at least once, which means it can be delivered *more* than once (a worker crashes after doing the work but before acknowledging). **Handlers must therefore be idempotent** — processing the same message twice must be safe. This is the single most important rule, and it reuses the [idempotency](retries_idempotency_and_timeouts.md) discipline: key the work so a repeat is a no-op.
- **Exactly-once is mostly a myth** end-to-end; what you actually build is at-least-once delivery plus an idempotent handler, which *behaves* like exactly-once effect.
- **Ordering is usually not guaranteed** across a queue with multiple workers. If order matters (events for one entity), partition by a key so one entity's messages go to one worker in order, or design handlers not to care.
- **Visibility timeout:** while a worker holds a message it's hidden; if the worker doesn't acknowledge in time, the message reappears for another worker. Set it longer than the work takes, or the job runs twice concurrently.

## Failure handling

- **Retry with backoff**, bounded — the same rules as any retry.
- **Dead-letter queue:** after N failures, move the message aside rather than retrying forever, and alert. A poison message that always fails will otherwise block or spin. Inspect the dead-letter queue; it's where bugs surface.
- **Make jobs resumable or safe to rerun** from the start, since a retry re-runs the whole handler.

## Choosing the mechanism

| Need | Reach for |
|---|---|
| Simple jobs, already have a database | A jobs table polled by a worker (fine at modest scale) |
| Already have Redis, want speed | A Redis-backed queue |
| Durability, routing, many consumers | A broker — RabbitMQ, NATS, or a cloud queue (SQS, Pub/Sub) |
| Event streaming, replay, high throughput | A log — Kafka or similar |

Start with the simplest that meets the durability you need. A database-backed queue is unglamorous and perfectly good until volume demands more; reaching for Kafka on day one is usually premature.

## Rules

- **Enqueue a reference, not the data.** Put an id in the message and load the record in the worker, so the message is small and can't go stale.
- **Make the enqueue part of the transaction** that creates the work (the transactional outbox pattern), or you can commit the data and lose the job, or send the job and roll back the data.
- **Observe the queue:** depth, age of the oldest message, and processing rate. A growing backlog is an early warning that workers can't keep up.

## Further reading

- The documentation for your chosen broker on delivery semantics and visibility timeouts — the details differ and decide your handler's correctness.
- [Retries, idempotency and timeouts](retries_idempotency_and_timeouts.md): the idempotency discipline queues depend on.

## References

Delivery-semantics terms (at-least-once, visibility timeout, dead-letter) are standard across message systems; verify the exact guarantees in the chosen broker's documentation.
