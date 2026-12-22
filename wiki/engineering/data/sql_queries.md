---
title: SQL Queries
summary: How SQL reads data — filtering, joining, grouping, window functions and CTEs — and the order the database evaluates a query in.
sensitivity: public
skills:
  - ../../../skills/engineering/data/tune_queries/SKILL.md
external: []
last_verified: 2026-12-11
---

# SQL Queries

> **In short:** A SQL query describes the result you want, not the steps to get it. The clauses are written `SELECT … FROM … WHERE … GROUP BY … HAVING … ORDER BY`, but they are evaluated roughly `FROM`, `WHERE`, `GROUP BY`, `HAVING`, `SELECT`, `ORDER BY` — which is why a column alias from `SELECT` cannot be used in `WHERE`. Joins combine tables, aggregates collapse groups, and window functions compute across rows without collapsing them.

SQL is declarative: you state what the result should contain and the database's planner decides how to produce it. Understanding the evaluation order explains most beginner surprises.

## Filtering and the evaluation order

`WHERE` filters individual rows before any grouping; `HAVING` filters groups after. Because `SELECT` runs late, an alias defined there is not visible to `WHERE` — a frequent error. The examples below run in SQLite; the SQL is standard except where noted.

<!-- check: run -->
```sql
CREATE TABLE orders (id INTEGER PRIMARY KEY, customer TEXT, amount INTEGER, status TEXT);
INSERT INTO orders (customer, amount, status) VALUES
  ('Ada', 120, 'paid'), ('Ada', 80, 'paid'), ('Bob', 200, 'paid'),
  ('Bob', 50, 'draft'), ('Cy', 300, 'paid');

SELECT customer, SUM(amount) AS total
FROM orders
WHERE status = 'paid'          -- rows first
GROUP BY customer              -- then collapse into groups
HAVING SUM(amount) >= 150      -- then filter groups (not the alias)
ORDER BY total DESC;           -- ORDER BY may use the SELECT alias
```

<!-- check: output -->
```text
Cy|300
Bob|200
Ada|200
```

## Joins combine tables

A join matches rows from two tables on a condition, usually a foreign key equalling a primary key:

| Join | Keeps |
|---|---|
| `INNER JOIN` | Only rows that match on both sides |
| `LEFT JOIN` | Every left row; `NULL` for the right where nothing matched |
| `FULL OUTER JOIN` | Every row from both sides (not in SQLite before 3.39) |
| `CROSS JOIN` | Every combination — rarely what you want |

The classic bug is a `LEFT JOIN` followed by a `WHERE` on the right table, which silently turns it back into an inner join (a real value can't be `NULL`); put that condition in the `ON` clause instead. Aggregating across a one-to-many join also double-counts — sum in a subquery, then join.

## Aggregates collapse, windows don't

`GROUP BY` with `SUM`, `COUNT`, `AVG` turns many rows into one per group. A **window function** computes across a set of rows but keeps every row — a running total, a rank, *this row's share of its group*. It is written with `OVER (PARTITION BY … ORDER BY …)`:

<!-- check: run -->
```sql
CREATE TABLE sales (rep TEXT, region TEXT, amount INTEGER);
INSERT INTO sales VALUES ('Ada','E',120),('Bob','E',80),('Cy','W',300),('Di','W',100);

SELECT rep, region, amount,
       SUM(amount) OVER (PARTITION BY region) AS region_total,
       RANK() OVER (PARTITION BY region ORDER BY amount DESC) AS rank_in_region
FROM sales
ORDER BY region, rank_in_region;
```

<!-- check: output -->
```text
Ada|E|120|200|1
Bob|E|80|200|2
Cy|W|300|400|1
Di|W|100|400|2
```

## CTEs name a subquery

A common table expression (`WITH name AS (…)`) gives a subquery a name and reads top to bottom, which is far clearer than nesting subqueries inside subqueries. A recursive CTE (`WITH RECURSIVE`) walks trees and generates sequences. Use CTEs to break a complex query into readable steps; on most databases they do not change the plan, but check if one becomes a performance wall.

## NULL is not a value

`NULL` means unknown, and it propagates: `amount = NULL` is never true (use `IS NULL`), and `amount <> 100` excludes `NULL` rows. Aggregates skip `NULL` (`COUNT(col)` counts non-nulls; `COUNT(*)` counts rows). Most SQL bugs around "missing rows" trace back to `NULL` behaving differently from a value.

## Further reading

- Markus Winand, [*Anatomy of an SQL Index*](https://use-the-index-luke.com/sql/anatomy): how the planner uses indexes to run these queries, and the matching article here on [indexes and query plans](indexes_and_query_plans.md).

## References

Standard SQL behaviour, verified by running the examples above in SQLite 3.
