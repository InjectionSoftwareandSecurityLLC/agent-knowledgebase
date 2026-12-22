---
title: Replication and Partitioning
summary: The two ways to grow a database past one machine's limits — replication (copies for availability and read scaling) and partitioning/sharding (splitting data for size and write scaling) — what each buys, what each costs, and the traps.
sensitivity: public
skills:
  - ../../../skills/engineering/data/choose_data_store/SKILL.md
external: []
last_verified: 2026-12-11
---

# Replication and Partitioning

> **In short:** Two different tools for two different problems. **Replication** keeps copies of the same data on several servers: it buys availability (a standby takes over if the primary dies) and read scaling (reads spread across copies), but a single primary still handles all writes, and copies lag. **Partitioning** (within one server) and **sharding** (across servers) split the data into pieces by a key: it buys size and write scaling, at the cost of queries and transactions that must now cross pieces. Reach for replication first — it is simpler and solves the commonest problems; partition only when one machine genuinely can't hold or write the data.

A single database server has limits: it can fail (one machine, one outage), it can be read-saturated, it can run out of space or write throughput. Replication and partitioning address different limits, and are often used together.

## Replication: copies of the whole dataset

Replication keeps the same data on more than one server. The standard arrangement allows "only one server to modify the data": the read/write node is the "primary" and the others are "standby" servers that track its changes.[^roles] A standby that can serve reads while it follows the primary is a "hot standby server".[^roles] If the primary fails, a standby is promoted (failover).

What it buys:
- **Availability.** Lose the primary, promote a standby, keep serving.
- **Read scaling.** Route read-only queries to standbys; the primary is freed for writes.
- **Locality / backups.** A standby in another region, or a copy to back up without loading the primary.

The central trade-off is synchronous versus asynchronous. A synchronous solution means "a data-modifying transaction is not considered committed until all servers have committed the transaction", which "guarantees that a failover will not lose any data";[^sync] an asynchronous one commits on the primary and ships changes afterward, so a crash can lose the most recent commits but performance is far better. The manual is blunt about the cost: "a fully synchronous solution over a slow network might cut performance by more than half, while an asynchronous one might have a minimal performance impact".[^perf]

**The trap: replication lag.** With asynchronous replication a standby is slightly behind the primary. Write a row then immediately read it from a standby and it may not be there yet ("read-your-writes" surprises). Either read your own recent writes from the primary, or require the read to wait for the standby to catch up.

**What replication does not solve:** write throughput and total size. Every replica holds the whole dataset and every replica must apply every write. For those, you partition.

## Partitioning: splitting the data

Partitioning is "splitting what is logically one large table into smaller physical pieces".[^part] Done within a single server (PostgreSQL's declarative partitioning) it keeps one database but many physical sub-tables; done across servers it is usually called **sharding**.

The split is by a **partition key**, one of three schemes:[^schemes]

| Scheme | Rows go to a partition by | Good for |
|---|---|---|
| Range | A range of key values (e.g. a date range) | Time-series; dropping old data by dropping a partition |
| List | An explicit list of key values | A small fixed set (region, tenant) |
| Hash | The hash of the key, modulo N | Spreading load evenly when no natural range fits |

What it buys:
- **Query performance** "particularly when most of the heavily accessed rows of the table are in a single partition or a small number of partitions"[^perf2] — the planner skips partitions a query can't touch (partition pruning).
- **Cheap bulk deletes.** Drop a whole partition (e.g. last year's data) instead of a huge `DELETE`.
- **Size and, when sharded, write throughput** — each shard holds and writes only its slice.

What it costs:
- **Cross-partition queries and transactions.** A query that doesn't filter on the partition key must touch every partition. Across shards, joins and transactions that span shards are slow or unavailable — wide-column and other sharded stores often drop "Cross-partition transactions", "Distributed joins" and "Foreign keys" entirely (see [choosing a data store](choosing_a_data_store.md)).[^cass]
- **A key you can't easily change.** Choosing the partition key is "a critical decision";[^count] too few partitions and they stay huge, too many and planning time and memory balloon.[^count] Re-sharding a live system is a major operation.

**The trap: a bad key creates hotspots.** Partition tenants by customer and one giant customer lands on one shard and overwhelms it; range-partition by time and all current writes hit the newest partition while the rest sit idle. The key must spread both data and load.

## Choosing

- One machine is fine until it isn't. Don't pre-shard.
- Hitting read load or needing failover → **replication** (simpler; solves availability and reads).
- Running out of space or write throughput → **partitioning**, then **sharding** when one machine can't hold or write the data.
- Both together is normal at scale: shards, each replicated.
- Sharding changes the data model — flows that cross shards get harder. Weigh that against a bigger single machine or a store designed for horizontal scale ([choosing a data store](choosing_a_data_store.md)). The deeper distributed-systems trade-offs (consistency, CAP) belong to the architecture material.

## Footnotes

[^roles]: The PostgreSQL Global Development Group, *PostgreSQL 19 Documentation*, Chapter 26: High Availability, Load Balancing, and Replication, §26.1 Comparison of Different Solutions. https://www.postgresql.org/docs/current/high-availability.html (accessed 2026-12-11).
[^sync]: *PostgreSQL 19 Documentation*, §26.1. https://www.postgresql.org/docs/current/high-availability.html (accessed 2026-12-11).
[^perf]: *PostgreSQL 19 Documentation*, §26.1 (performance trade-off). https://www.postgresql.org/docs/current/high-availability.html (accessed 2026-12-11).
[^part]: *PostgreSQL 19 Documentation*, §5.13.1 Overview (Table Partitioning). https://www.postgresql.org/docs/current/ddl-partitioning.html (accessed 2026-12-11).
[^schemes]: *PostgreSQL 19 Documentation*, §5.13.1 Overview — Range, List and Hash Partitioning. https://www.postgresql.org/docs/current/ddl-partitioning.html (accessed 2026-12-11).
[^perf2]: *PostgreSQL 19 Documentation*, §5.13.1 Overview (benefits). https://www.postgresql.org/docs/current/ddl-partitioning.html (accessed 2026-12-11).
[^cass]: The Apache Cassandra project, *Cassandra Documentation*, Architecture: Overview (operations not supported). https://cassandra.apache.org/doc/latest/cassandra/architecture/overview.html (accessed 2026-12-11).
[^count]: *PostgreSQL 19 Documentation*, §5.13.6 Best Practices for Declarative Partitioning. https://www.postgresql.org/docs/current/ddl-partitioning.html (accessed 2026-12-11).
