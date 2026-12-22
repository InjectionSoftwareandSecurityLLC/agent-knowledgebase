---
title: Indexes and Query Plans
summary: What a database index is, how the planner decides to use one, and how to read a query plan to find and fix a slow query.
sensitivity: public
skills:
  - ../../../skills/engineering/data/tune_queries/SKILL.md
external: []
last_verified: 2026-12-11
---

# Indexes and Query Plans

> **In short:** An index is a sorted copy of one or more columns that lets the database find rows without scanning the whole table — the difference between a dictionary and reading every page. The planner chooses whether to use one. When a query is slow, read its plan: a full scan of a large table where you expected an index lookup is the usual culprit, and the fix is usually an index whose leading column matches the query's filter.

Without an index, finding rows means a **full table scan**: read every row and test it. That is fine for a small table and ruinous for a large one. An index trades some write cost and disk space for fast lookup.

## What an index is

Most indexes are a B-tree: the indexed columns kept sorted, with pointers back to the rows.[^anatomy] Because it is sorted, the database can binary-search it, jump to a range, and read results already in order. PostgreSQL offers several index types — B-tree, Hash, GiST, SP-GiST, GIN and BRIN — and B-tree is the default, fitting the most common situations.[^pgidx] A primary key gets an index automatically; a unique constraint is enforced by one.

The cost side is real: every index must be updated on every insert, update and delete of its columns, and it takes space. So index the columns you search and join on, not every column.

## When the planner uses one

An index helps a query only when its structure fits. The rules that decide it:

- **The leading column must be used.** An index on `(a, b)` helps a filter on `a`, or on `a` and `b`, but not one on `b` alone — like a phone book sorted by surname then first name is useless for finding a first name.
- **The filter must be a range the sorted order can exploit:** equality and `>`, `<`, `BETWEEN`, and a prefix `LIKE 'abc%'`. A leading wildcard (`LIKE '%abc'`) or a function on the column (`WHERE lower(email) = …`) defeats a plain index, unless you build an index on that expression.
- **Selectivity matters.** If a filter matches most of the table, scanning is actually cheaper than bouncing between index and table, and the planner will — correctly — ignore the index.
- **A covering index** that contains every column the query needs lets the database answer from the index alone, skipping the table entirely.

## Read the plan

Every database can show how it will run a query. In SQLite it is `EXPLAIN QUERY PLAN <query>`; in PostgreSQL, `EXPLAIN ANALYZE <query>`, which also runs it and reports real timings. Read it for:

- **`SCAN` vs `SEARCH`** (SQLite's words): a `SEARCH … USING INDEX` is a lookup; a `SCAN` is reading the whole table. A scan on a big table in a query you run often is the thing to fix.
- **The join order and method**, and whether each side uses an index.
- In PostgreSQL, **estimated vs actual rows**: a large gap means the planner's statistics are stale — run `ANALYZE`.

Change one index, re-read the plan, and keep the change only if the plan improved. Guessing at indexes without reading plans adds write cost for no gain.

## Common fixes

| Symptom in the plan | Usual fix |
|---|---|
| Full scan filtering on one column | Index that column |
| Scan filtering on two columns | Composite index, most selective (or the equality) column first |
| Index ignored for `lower(x)` or `x||y` | Index on that expression |
| Sort step on a column you `ORDER BY` a lot | Index in that order, so the read comes out sorted |
| Slow `LEFT JOIN` aggregate | Index the join key on the joined table |

## Don't over-index

Each index slows writes and can mislead the planner. Start with the primary key and foreign keys (index every foreign key — joins and cascades use them), add indexes to match the queries that are actually slow, and drop indexes no plan uses. Measure on data the size of production; an index's value only shows at scale.

## Further reading

- Markus Winand, [*Use The Index, Luke!*](https://use-the-index-luke.com/): a thorough, vendor-neutral guide to indexing and plans.
- PostgreSQL documentation, [*Index Types*](https://www.postgresql.org/docs/current/indexes-types.html): when each non-B-tree type earns its place.

## References

[^anatomy]: Markus Winand, *Anatomy of an SQL Index*, Use The Index, Luke!. https://use-the-index-luke.com/sql/anatomy (accessed 2026-12-11).
[^pgidx]: The PostgreSQL Global Development Group, *Index Types*, PostgreSQL 19 documentation. https://www.postgresql.org/docs/current/indexes-types.html (accessed 2026-12-11).
