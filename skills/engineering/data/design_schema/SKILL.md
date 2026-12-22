---
name: design_schema
description: >
  Design a relational schema the maintainer's way: keys, relationships,
  constraints that the database enforces, and when to denormalize. Use when
  creating or changing tables in any SQL database.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/data/relational_modeling.md
  - ../../../../wiki/engineering/data/transactions_and_isolation.md
external: []
---

# Design a Schema

**Use this when:** creating or changing tables in any SQL database.

## Rules
- **Every table has a primary key.** Default to a surrogate (integer or UUID) *and* a `UNIQUE` constraint on the natural key; never rely on a natural key alone.
- **Every reference is a real foreign key.** In SQLite, enable them per connection (`PRAGMA foreign_keys=ON`). Choose the on-delete behaviour deliberately.
- **Push every rule into the schema:** `NOT NULL`, `UNIQUE`, `FOREIGN KEY`, `CHECK`, and a default where sensible. A rule only in application code is a rule that will be broken.
- **Nullable means "unknown is a real state".** If it isn't, make the column `NOT NULL`.
- **One fact, one place.** Normalize to third normal form first; denormalize only a specific read a query plan proves slow, and write down why.
- **Store instants as UTC; use a `DATE` type for plain dates** ([dates and time zones](../../../../wiki/engineering/data/dates_and_time_zones.md)).
- **Pick types deliberately.** On SQLite, use `STRICT` tables for a schema your app owns.

## Steps
1. List the entities and their relationships (one-to-many, many-to-many via a join table, one-to-one) before writing DDL.
2. Write `CREATE TABLE` with keys and every constraint; add an index on each foreign key.
3. Apply it as a migration, never by hand on a live database ([migrate_schema](../migrate_schema/SKILL.md)).
4. Check a representative query's plan before assuming it's fast ([tune_queries](../tune_queries/SKILL.md)).

## Decisions
- If a value must be unique but you also want a stable key → surrogate PK plus a unique constraint on the value.
- If the data is naturally one-writer and file-shaped → SQLite ([use_sqlite](../use_sqlite/SKILL.md)); if many machines write concurrently → a client/server database.
- If the schema holds more than one customer's data → also [isolate_tenants](../../../defensive_security/data_protection/isolate_tenants/SKILL.md).
- If unsure → grill the maintainer.
