---
title: Schema Migrations
summary: How to change a database schema that already holds data, safely and reversibly, including the expand-and-contract pattern for zero-downtime changes.
sensitivity: public
skills:
  - ../../../skills/engineering/data/migrate_schema/SKILL.md
external: []
last_verified: 2026-12-11
---

# Schema Migrations

> **In short:** A migration is a versioned, ordered change to a schema that already holds data. Keep migrations in source control, apply them in order, and record which have run. A change that would break the currently-running code is done in stages — add the new shape, move the data and code, then remove the old — so the application keeps working throughout.

Once a database holds real data, you cannot just edit the schema; you must transform what is there without losing it and without breaking the code that is running against it. That is what a migration system is for.

## The shape of a migration system

Every migration tool, in any language, shares the same bones:

- **Each change is a file**, numbered or timestamped so the order is unambiguous, and committed to source control beside the code that needs it.
- **A table in the database records which migrations have run**, so applying is idempotent: run the tool and it applies only what is new.
- **Migrations run in one transaction each** where the database allows DDL in a transaction (PostgreSQL does; SQLite mostly does; MySQL historically did not), so a failed migration leaves no half-changed schema.
- **Forward is mandatory; backward is a bonus.** A tested roll-forward fix is often safer than a down-migration that has to undo a data change. Write down migrations where cheap, but don't trust an untested one.

## Make migrations safe to run

- **Never edit a migration that has already run anywhere.** Its effect is baked into every database that applied it. Fix it with a new migration.
- **Separate schema change from data backfill** for a large table: a long `UPDATE` can lock it. Backfill in batches, outside the schema transaction.
- **Beware locks.** On a big table, adding a column with a volatile default, or an index without the concurrent option, can lock writes for the whole operation. Know your database's rules (PostgreSQL's `CREATE INDEX CONCURRENTLY`, adding a column without a rewrite).

## Expand and contract

The hard case is a change that the running code cannot survive — renaming a column, splitting a table, tightening a constraint — when you cannot stop the application. Do it in three deploys, never one:

1. **Expand.** Add the new column or table. Change the code to write *both* old and new, and read the old. Backfill the new from the old. Nothing yet depends on the new shape.
2. **Migrate.** Switch the code to read the new shape. Both are still written, so a rollback is safe.
3. **Contract.** Once nothing reads or writes the old shape, drop it in a final migration.

Each step is independently deployable and reversible, which is what makes the overall change safe under load. A column rename becomes: add `new`, write both, backfill, read `new`, stop writing `old`, drop `old`.

## Tie migrations to deploys

A migration and the code that depends on it are one change in two parts. The rule that keeps them consistent: **the new schema must work with the old code, and the new code must work with the old schema**, for the window where both are live during a rollout. Expand-and-contract exists precisely to keep that true. Run migrations as a step of the deploy, and make the app refuse to start against a schema older than it expects.

## Further reading

- Your database's documentation on which DDL is transactional and which operations take locks — the two facts that decide whether a migration is safe to run live.
- Martin Fowler and Pramod Sadalage, *Evolutionary Database Design*: the origin of expand-and-contract thinking.

## References

Framework-agnostic practice; the locking and transactional-DDL specifics must be checked against the database in use (PostgreSQL and SQLite documentation).
