---
name: use_sqlite
description: >
  Use SQLite well: when it's the right store, STRICT tables, WAL for
  concurrency, foreign-key enforcement, and safe backups. Use when a project
  stores data in SQLite.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/data/sqlite.md
external: []
---

# Use SQLite

**Use this when:** a project keeps data in SQLite (app/device data, a local tool, tests, a modest-write site).

## Rules
- **Right tool check:** SQLite suits one-writer, file-shaped data. Many machines writing at once → a client/server database instead.
- **Use `STRICT` tables** for a schema the application owns, so column types are enforced.
- **Turn on WAL once per database** (`PRAGMA journal_mode=WAL`) for concurrent readers with a writer. Still one writer at a time.
- **Enable foreign keys on every connection** (`PRAGMA foreign_keys=ON`) — SQLite doesn't by default.
- **Set a `busy_timeout`** so a connection waits for the write lock instead of failing at once.
- **Prefer a pure-language driver** (e.g. pure-Go) when shipping a single static binary.
- **Back up with the backup API, `VACUUM INTO`, or `.backup`** — never by copying the file mid-write.

## Steps
1. Open the database; set `journal_mode=WAL`, `foreign_keys=ON`, `busy_timeout` on each connection.
2. Define tables `STRICT`, with keys, constraints and foreign-key indexes ([design_schema](../design_schema/SKILL.md)).
3. Keep schema changes in migrations ([migrate_schema](../migrate_schema/SKILL.md)).
4. Run `PRAGMA optimize` periodically; back up with a consistent-snapshot method.

## Decisions
- If writes start contending despite WAL → batch writes, or move to a client/server database.
- If the file must be copied live → use `VACUUM INTO` to a snapshot, not `cp`.
- If unsure → grill the maintainer.
