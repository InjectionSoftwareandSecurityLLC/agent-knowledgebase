---
name: migrate_schema
description: >
  Change a schema that already holds data safely: versioned migrations in
  source control, applied in order, with expand-and-contract for changes the
  running code can't survive. Use when altering a populated database.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/data/schema_migrations.md
external: []
---

# Migrate a Schema

**Use this when:** changing a schema that already holds data, especially while code runs against it.

## Rules
- **Every change is a versioned migration file** in source control, applied in order, with a table recording what has run. No hand edits on a live database.
- **Never edit a migration that has already run** anywhere. Fix it with a new one.
- **The new schema works with the old code, and the new code with the old schema**, for the whole rollout window.
- **A change the running code can't survive is done in three deploys** (expand, migrate, contract), never one.
- **Separate schema change from data backfill** on large tables; backfill in batches outside the schema transaction.
- **Know your lock rules:** adding a column or index can lock a big table (PostgreSQL: `CREATE INDEX CONCURRENTLY`; avoid a volatile default on a large table).
- **Wrap each migration in a transaction** where the database allows DDL in one.

## Steps
1. Write the forward migration; add a tested down migration where it's cheap.
2. For a breaking change: add the new shape; deploy code that writes both and reads the old; backfill; deploy code that reads the new; stop writing the old; drop the old.
3. Run migrations as a deploy step; make the app refuse to start against an older-than-expected schema.
4. Test the migration on a copy the size of production before running it live.

## Decisions
- If a migration locks a big table too long → split it: online index build, batched backfill, short final switch.
- If a down migration would lose data → don't rely on it; roll forward with a tested fix.
- If unsure → grill the maintainer.
