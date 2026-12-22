---
name: background_jobs
description: >
  Move slow or deferrable work out of the request into a queue and worker,
  with idempotent handlers, bounded retries and a dead-letter path. Use when
  work is too slow or failure-prone to do inside a request.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/backend/background_jobs_and_queues.md
  - ../../../../wiki/engineering/backend/retries_idempotency_and_timeouts.md
external: []
---

# Background Jobs

**Use this when:** work is slow, external, deferrable or scheduled, and shouldn't block the request.

## Rules
- **Handlers are idempotent.** Delivery is at-least-once; the same message can arrive twice. Key the work so a repeat is a no-op.
- **Enqueue a reference (an id), not the data,** and load the record in the worker.
- **Enqueue inside the transaction that creates the work** (transactional outbox), or you'll lose jobs or send phantom ones.
- **Retry with bounded exponential backoff;** after N failures move to a dead-letter queue and alert — never retry forever.
- **Set the visibility timeout longer than the work takes,** or the job runs twice at once.
- **Don't assume ordering** across workers; partition by key if order matters.
- **Observe queue depth and oldest-message age;** a growing backlog means workers can't keep up.

## Steps
1. Choose the simplest durable mechanism that fits (DB-backed table → Redis → broker → log), by the durability and throughput you need.
2. Enqueue a small reference message within the creating transaction.
3. Write an idempotent handler; set visibility timeout > work time; make it safe to rerun from the start.
4. Add retry/backoff, a dead-letter queue with alerting, and queue metrics.

## Decisions
- If the user needs the result now to continue → it isn't background work; do it inline or stream progress.
- If a poison message keeps failing → dead-letter it and inspect; don't let it block the queue.
- If unsure → grill the maintainer.
