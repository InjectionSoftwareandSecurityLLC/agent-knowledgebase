---
title: Relational Data Modeling
summary: How to turn a domain into tables — keys, relationships, constraints and normalization — so the database itself keeps the data correct.
sensitivity: public
skills:
  - ../../../skills/engineering/data/design_schema/SKILL.md
external: []
last_verified: 2026-12-11
---

# Relational Data Modeling

> **In short:** A relational model stores data as tables of rows, each built around a primary key that identifies a row and foreign keys that link tables. Normalization removes duplicated facts so a change is made in one place. Constraints — not null, unique, foreign key, check — let the database reject bad data, which is more reliable than hoping every code path validates.

The job of a schema is to make the valid states of your data easy to represent and the invalid ones impossible. Most of that work is choosing keys, drawing relationships, and declaring constraints the database enforces for you.

## Keys identify rows

Every table needs a **primary key**: one or more columns whose value is unique and never null, so a row can be pointed to unambiguously. Two styles:

| Key | Is | Good | Watch for |
|---|---|---|---|
| Natural | A real attribute already unique (an ISBN, an email) | No extra column; meaningful | Real-world values change and repeat more than you expect |
| Surrogate | A generated value with no meaning (auto-increment integer, UUID) | Stable, never needs to change | Says nothing; you still need a unique constraint on the natural key |

A safe default is a surrogate integer or UUID primary key **plus** a unique constraint on whatever is naturally unique, so the database still forbids two users with the same email.

## Relationships are foreign keys

A **foreign key** says a column's values must exist as a primary key in another table. It encodes the three relationship shapes:

- **One-to-many** (an author has many books): the "many" side carries a foreign key to the "one". The most common shape.
- **Many-to-many** (books and authors): a third *join table* whose rows are a pair of foreign keys.
- **One-to-one** (a user and their profile): a foreign key with a unique constraint, or the same primary key in both tables.

A foreign key also controls what happens when the referenced row is deleted: cascade removes the dependents, restrict forbids the delete, set-null orphans them. Choose deliberately; the default varies by database, and in SQLite foreign-key enforcement is off unless you enable it per connection.

## Normalization removes duplication

Normalization is organising columns so each fact lives in exactly one place. The practical targets:[^norm]

- **First normal form:** no repeating groups or comma-lists in a column; one value per cell. Store a book's three authors as three rows, not one `A, B, C` string.
- **Second and third normal form:** every non-key column depends on the whole key and nothing but the key. A column that depends on something that isn't the key — a customer's city sitting in the orders table — moves to where its key lives.

The payoff is that an update touches one row. Keep a customer's address on every order and a move means updating many rows and risking disagreement; keep it once in the customers table and there is one place to change.

## When to denormalize

Denormalization — keeping a copy of a value to avoid a join — is a deliberate performance trade made after measurement, not a starting point. The cost is that you now own keeping the copies in step, usually with a trigger or careful application code. Normalize first; denormalize a specific hot read when a query plan proves you must, and write down why.

## Constraints are the real guardrail

Application code forgets; the database does not. Declare the rules in the schema: not-null for anything that must have a value; unique for anything that must not repeat; a foreign key for every reference; a check for value rules (a non-negative price, a status drawn from a fixed set); and a default where there is a sensible one. Each constraint is a bug that can never reach the data, enforced no matter which service or script writes. A nullable column, by contrast, is a question every reader must answer — so make a column nullable only when "unknown" is a real, distinct state.

## Further reading

- The SQLite and PostgreSQL `CREATE TABLE` references: the exact constraint syntax each supports.
- Wikipedia, [*Database normalization*](https://en.wikipedia.org/wiki/Database_normalization): the normal forms with worked examples and cited primary sources.

## References

[^norm]: *Database normalization*, Wikipedia. https://en.wikipedia.org/wiki/Database_normalization (accessed 2026-12-11). Follows E. F. Codd's normal forms; see the article's cited primary sources.
