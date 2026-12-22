---
title: SQLite
summary: What SQLite is, the jobs it's the right tool for, its flexible typing and STRICT tables, and how to run it concurrently with WAL.
sensitivity: public
skills:
  - ../../../skills/engineering/data/use_sqlite/SKILL.md
external: []
last_verified: 2026-12-11
---

# SQLite

> **In short:** SQLite is a full SQL database that lives in a single file in your process, with no server. It is the right choice for application data, local tools, tests and small-to-medium sites, and the wrong one for many machines writing to one database at once. Its typing is flexible by default; use `STRICT` tables when you want the column type enforced. For concurrent readers and a writer, turn on WAL mode and enable foreign keys per connection.

SQLite is not a cut-down database; it is a complete SQL engine that happens to need no server. The whole database is one file, opened directly by your program. That changes what it is good at.

## When to use it

SQLite's own guidance frames it as a "[r]eplacement for ad hoc disk files"[^whentouse] and an application file format, not a competitor to client/server databases for every job. It fits:

- **Application and device data** — the store behind a desktop, mobile or CLI app. The maintainer's own tools use it this way.
- **A website's database** when writes are modest; one busy writer is fine, thousands of simultaneous writers are not.
- **Tests and local development**, where an in-memory or throwaway file database needs no setup.
- **A durable file format** — a structured document you query, instead of a bespoke binary blob.

It is the wrong tool when many separate machines must write to the same database at once, or when you need per-row network concurrency — that is what a client/server database (PostgreSQL) is for. SQLite allows only one writer at a time.

## Flexible typing, and STRICT

By default a SQLite column has a *type affinity*, not a fixed type: it will store a string in an integer column rather than reject it. The project is explicit that "[f]lexible typing is a feature of SQLite, not a bug".[^types] It can still surprise code that assumes a column holds one type.

Since version 3.37.0 (2021-11-27) SQLite offers `STRICT` tables,[^types] where each column's declared type is enforced and a mismatch is an error. For a schema written and owned by your application, `STRICT` is usually what you want — it brings SQLite in line with the type discipline of other databases. Add `STRICT` after the closing parenthesis of `CREATE TABLE`.

<!-- check: run -->
```sql
CREATE TABLE t (id INTEGER PRIMARY KEY, n INTEGER) STRICT;
INSERT INTO t (n) VALUES (42);
SELECT id, n, typeof(n) FROM t;
```

<!-- check: output -->
```text
1|42|integer
```

## Concurrency with WAL

The default rollback journal lets readers and writers block each other. Write-Ahead Logging mode changes that: "readers do not block writers and a writer does not block readers",[^wal] so a web app with many concurrent reads and the occasional write runs smoothly. Turn it on once per database (`PRAGMA journal_mode=WAL;`); it is persistent. There is still at most one writer at a time — WAL removes reader/writer contention, not the single-writer rule.

Two more per-connection pragmas matter. `PRAGMA foreign_keys=ON;` must be set on every connection, because SQLite does not enforce foreign keys unless you ask. A `busy_timeout` tells a connection to wait rather than fail immediately when another holds the write lock.

## Operational notes

- **One file, so back up the file** — but not by copying it mid-write; use the backup API, `VACUUM INTO`, or the `.backup` command, which capture a consistent snapshot.
- **`PRAGMA optimize`** periodically keeps the planner's statistics fresh.
- **Pure-Go and other embedded drivers exist** (the maintainer's Go tools use one), so SQLite ships inside a single static binary with no external dependency — part of why it suits distributed desktop tools.

## Further reading

- SQLite, [*Appropriate Uses For SQLite*](https://www.sqlite.org/whentouse.html): the project's own, honest account of where it fits and where it doesn't.
- SQLite, [*Datatypes In SQLite*](https://www.sqlite.org/datatype3.html): type affinity and `STRICT` tables in full.

## References

[^whentouse]: SQLite, *Appropriate Uses For SQLite*. https://www.sqlite.org/whentouse.html (accessed 2026-12-11).
[^types]: SQLite, *Datatypes In SQLite*. https://www.sqlite.org/datatype3.html (accessed 2026-12-11).
[^wal]: SQLite, *Write-Ahead Logging*. https://www.sqlite.org/wal.html (accessed 2026-12-11).
