---
name: tune_queries
description: >
  Make a slow SQL query fast by reading its plan and indexing to match, rather
  than guessing. Use when a query is slow or a table has grown.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/data/indexes_and_query_plans.md
  - ../../../../wiki/engineering/data/sql_queries.md
  - ../../../../wiki/engineering/data/postgresql.md
external: []
---

# Tune Queries

**Use this when:** a query is slow, or a table has grown enough that one might be.

## Rules
- **Read the plan before changing anything:** `EXPLAIN QUERY PLAN` (SQLite) or `EXPLAIN ANALYZE` (PostgreSQL). A full scan of a large table in a frequent query is the thing to fix.
- **Index to match the query:** the filter's leading column first; for two columns, the equality or most selective one first.
- **Index every foreign key** — joins and cascades need it.
- **A function or leading wildcard on a column defeats its index.** Index the expression, or rewrite the query.
- **Change one index, re-read the plan, keep it only if the plan improved.** Measure on production-size data.
- **Don't over-index:** every index slows writes. Drop indexes no plan uses.
- **Fix the query too, not just indexes:** a `WHERE` on the right table of a `LEFT JOIN` (move it to `ON`), aggregating across a one-to-many join (sum in a subquery first).

## Steps
1. Capture the slow query and run its plan.
2. Identify the scan or sort to remove; add or adjust one index (or rewrite the query).
3. Re-run the plan and the timing; confirm the improvement.
4. In PostgreSQL, if estimated and actual rows diverge, run `ANALYZE` and re-check.

## Decisions
- If a filter matches most of the table → a scan is correct; don't force an index.
- If reads need columns from the table after an index seek → consider a covering index.
- If unsure → grill the maintainer.
