---
title: PostgreSQL
summary: What PostgreSQL gives you over a minimal SQL database — MVCC so readers and writers don't block, a rich type system, several index types, and extensions — and the operational facts that bite.
sensitivity: public
skills:
  - ../../../skills/engineering/data/tune_queries/SKILL.md
external: []
last_verified: 2026-12-11
---

# PostgreSQL

> **In short:** PostgreSQL is a server-based relational database with strong concurrency through MVCC — reading never blocks writing and writing never blocks reading — a deep type system, and several specialised index types beyond the default B-tree. Reach for it when a single file ([SQLite](sqlite.md)) is no longer enough: many clients writing at once, large data, or features like `jsonb`, full-text search and custom types. Its concurrency model has one cost you must manage: dead row versions that `VACUUM` reclaims.

PostgreSQL is a client/server SQL database. Where [SQLite](sqlite.md) is a library in your process, PostgreSQL is a separate process that many clients connect to over a socket, which is what makes it fit workloads with many concurrent writers. The current major version is 19, released November 2026.[^ver]

## MVCC: why readers and writers don't block

The behaviour that most shapes how PostgreSQL performs under load is Multiversion Concurrency Control. Each statement "sees a snapshot of data (a database version) as it was some time ago, regardless of the current state of the underlying data".[^mvcc] Instead of locking a row to read it, the database keeps multiple versions of a row and shows each transaction the version consistent with its snapshot.

The practical payoff is stated plainly in the manual: "locks acquired for querying (reading) data do not conflict with locks acquired for writing data, and so reading never blocks writing and writing never blocks reading".[^mvcc2] A long analytics query does not stall your writers, and a busy writer does not stall your readers. (How this maps to the SQL isolation levels is in [transactions and isolation](transactions_and_isolation.md).)

The cost is that an `UPDATE` or `DELETE` does not overwrite or remove a row; it writes a new version and marks the old one dead. Dead versions accumulate until `VACUUM` reclaims them (autovacuum does this in the background). A table that is updated heavily can "bloat" with dead rows if autovacuum can't keep up — the single most common PostgreSQL performance surprise. Watch for it on hot tables.

## A deep type system

Beyond the usual numbers, text and timestamps, PostgreSQL has types that remove whole categories of application code:

- **`jsonb`** — binary JSON, indexable and queryable. Lets one column hold semi-structured data without giving up SQL. (On storing documents versus a document database, see [choosing a data store](choosing_a_data_store.md).)
- **Arrays**, **ranges** (e.g. a `tstzrange` for a booking), **`uuid`**, **`inet`/`cidr`** for network addresses, **`numeric`** for exact decimals (money; see [dates and time zones](dates_and_time_zones.md) for the time side).
- **Enumerated** and **composite** types, and user-defined domains with constraints.

Picking the right type pushes correctness into the database rather than scattering validation through application code.

## Index types

PostgreSQL offers several index types, each suited to different clauses: "B-tree, Hash, GiST, SP-GiST, GIN, BRIN, and the extension bloom".[^idx] `CREATE INDEX` builds a B-tree by default, "which fit the most common situations";[^idx] the others are selected with `USING`.

| Type | Good for |
|---|---|
| B-tree (default) | Equality and range on sortable data; also `LIKE 'foo%'` anchored patterns[^btree] |
| Hash | Simple equality only; stores a 32-bit hash of the value[^hash] |
| GIN | "inverted indexes" for "data values that contain multiple component values, such as arrays"[^gin] — also `jsonb` and full-text |
| GiST | An infrastructure for many strategies, e.g. geometric and nearest-neighbour searches[^gist] |
| BRIN | "Block Range INdexes" — tiny summaries of physical block ranges, best when values correlate with physical row order[^brin] (e.g. an append-only time series) |

The lesson: the default B-tree is right most of the time, but a `jsonb` or array column queried for containment wants a GIN index, and a huge append-only table ordered by time wants BRIN. Reading the plan tells you which ([tune queries](../../../skills/engineering/data/tune_queries/SKILL.md), [indexes and query plans](indexes_and_query_plans.md)).

## Extensions

Much of PostgreSQL's reach comes from extensions loaded with `CREATE EXTENSION`: `pg_trgm` for trigram/fuzzy text matching, `postgis` for geospatial data, `pg_stat_statements` for query statistics, and [pgvector](https://github.com/pgvector/pgvector) for "exact and approximate nearest neighbor search"[^pgv] over embeddings — which lets one database hold both your relational data and your vector search instead of running a separate store.

## Operational facts that bite

- **Connections are heavyweight.** Each is a backend process. A web app that opens a connection per request will exhaust the server; put a pooler (PgBouncer, or your driver's pool) in front.
- **Autovacuum is not optional.** On write-heavy tables, tune it rather than disabling it; bloat and transaction-ID wraparound are real outages.
- **`VACUUM` reclaims space for reuse but does not usually return it to the OS;** `VACUUM FULL` does but takes an exclusive lock.
- **Scaling writes past one machine** means replication and partitioning — see [replication and partitioning](replication_and_partitioning.md). A single primary handles writes; standbys serve reads.

**Defending it in operation:** [Postgres Row-Level Security](../../defensive_security/data_protection/postgres_row_level_security.md) (Defensive Security).

## Footnotes

[^ver]: The PostgreSQL Global Development Group, *PostgreSQL 19 Documentation*, "PostgreSQL 19 Released!" (November 19, 2026). https://www.postgresql.org/docs/current/mvcc-intro.html (accessed 2026-12-11).
[^mvcc]: *PostgreSQL 19 Documentation*, §13.1 Introduction (Concurrency Control). https://www.postgresql.org/docs/current/mvcc-intro.html (accessed 2026-12-11).
[^mvcc2]: *PostgreSQL 19 Documentation*, §13.1 Introduction. https://www.postgresql.org/docs/current/mvcc-intro.html (accessed 2026-12-11).
[^idx]: *PostgreSQL 19 Documentation*, §11.2 Index Types. https://www.postgresql.org/docs/current/indexes-types.html (accessed 2026-12-11).
[^btree]: *PostgreSQL 19 Documentation*, §11.2.1 B-Tree. https://www.postgresql.org/docs/current/indexes-types.html (accessed 2026-12-11).
[^hash]: *PostgreSQL 19 Documentation*, §11.2.2 Hash. https://www.postgresql.org/docs/current/indexes-types.html (accessed 2026-12-11).
[^gin]: *PostgreSQL 19 Documentation*, §11.2.5 GIN. https://www.postgresql.org/docs/current/indexes-types.html (accessed 2026-12-11).
[^gist]: *PostgreSQL 19 Documentation*, §11.2.3 GiST. https://www.postgresql.org/docs/current/indexes-types.html (accessed 2026-12-11).
[^brin]: *PostgreSQL 19 Documentation*, §11.2.6 BRIN. https://www.postgresql.org/docs/current/indexes-types.html (accessed 2026-12-11).
[^pgv]: pgvector contributors, *pgvector*, repository README. https://github.com/pgvector/pgvector (accessed 2026-12-11).
