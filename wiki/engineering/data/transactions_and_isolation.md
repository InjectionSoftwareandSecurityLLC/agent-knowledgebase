---
title: Transactions and Isolation
summary: What a transaction guarantees (ACID), what can go wrong when transactions run at once, and what each isolation level does and costs.
sensitivity: public
skills:
  - ../../../skills/engineering/data/design_schema/SKILL.md
external: []
last_verified: 2026-12-11
---

# Transactions and Isolation

> **In short:** A transaction groups statements so they all commit or all roll back, and so other transactions see a consistent view. Running transactions at once can cause anomalies — dirty reads, non-repeatable reads, phantoms, lost updates. Isolation levels trade concurrency for safety: Read Committed (PostgreSQL's default) prevents dirty reads; Serializable behaves as if transactions ran one at a time. SQLite is Serializable by default; its price is coarse locking.

A transaction is the unit of "all or nothing". The classic properties are ACID: **Atomic** (all statements commit or none do), **Consistent** (constraints hold at commit), **Isolated** (concurrent transactions don't corrupt each other's view), and **Durable** (a committed change survives a crash).

## The anomalies isolation prevents

When transactions overlap, four things can go wrong:

| Anomaly | What happens |
|---|---|
| Dirty read | You read another transaction's uncommitted change, which may roll back |
| Non-repeatable read | You read a row twice and get different values because another transaction committed between |
| Phantom read | You run the same query twice and new rows appear because another transaction inserted |
| Lost update | Two transactions read, modify and write the same row; one overwrites the other |

## The levels

The SQL standard defines levels by which anomalies they forbid; higher levels forbid more and allow less concurrency.

- **Read Committed.** You never see uncommitted data, but a row can change between two reads. "Read Committed is the default isolation level in PostgreSQL",[^pg] and a good default for web apps: each statement sees a snapshot as of when it began.[^pg]
- **Repeatable Read.** Rows you have read won't change under you for the transaction's life; PostgreSQL implements this as a snapshot of the whole database as of the transaction's start.
- **Serializable.** The strongest: the result is as if the transactions ran one after another. It prevents every anomaly above, at the cost of more aborted transactions (which you must retry) or more locking.

SQLite is simpler: it "implements serializable transactions"[^sqlite] by design. Its concurrency instead comes from WAL mode, where "readers do not block writers and a writer does not block readers",[^wal] but it still allows only one writer at a time.

## Lost updates: the trap in application code

The read-modify-write cycle — read a balance, add to it in code, write it back — loses updates when two requests interleave, and no default level stops it, because to the database they are two separate statements. Two fixes:

- **Do the arithmetic in SQL:** `UPDATE accounts SET balance = balance + 100 WHERE id = 1` is atomic; the database reads and writes in one locked step.
- **Optimistic concurrency:** add a `version` column, and `UPDATE … WHERE id = 1 AND version = 7`; if it updates zero rows, someone else changed it — reread and retry.

## Keep transactions short

A transaction holds resources (locks, snapshots, a slot that blocks cleanup) until it ends. The rules:

- **Begin late, commit promptly.** Don't open a transaction and then wait on a network call or user input inside it.
- **Never hold a transaction across a request boundary.** Gather the input first, then do the whole change in one short transaction.
- **Be ready to retry.** At Serializable (and PostgreSQL's Repeatable Read), the database may abort a transaction for a serialization failure; the correct response is to run it again, so write transactions to be idempotent on retry.
- **Touch rows in a consistent order** across the codebase, or two transactions locking the same rows in opposite orders will deadlock.

## Further reading

- PostgreSQL documentation, [*Transaction Isolation*](https://www.postgresql.org/docs/current/transaction-iso.html): each level with exact guarantees and examples.
- SQLite, [*Isolation In SQLite*](https://www.sqlite.org/isolation.html) and [*Write-Ahead Logging*](https://www.sqlite.org/wal.html): how a single-file database gets concurrency.

## References

[^pg]: The PostgreSQL Global Development Group, *Transaction Isolation*, PostgreSQL 19 documentation, Read Committed Isolation Level. https://www.postgresql.org/docs/current/transaction-iso.html (accessed 2026-12-11).
[^sqlite]: SQLite, *Isolation In SQLite*. https://www.sqlite.org/isolation.html (accessed 2026-12-11).
[^wal]: SQLite, *Write-Ahead Logging*. https://www.sqlite.org/wal.html (accessed 2026-12-11).
