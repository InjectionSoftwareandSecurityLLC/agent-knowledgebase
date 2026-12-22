---
sensitivity: public
---

# Data

How to store data and get it back correctly and quickly: modeling, SQL, indexing, transactions, the stores themselves, and the formats data travels in. The matching how-to skills are in [skills/engineering/data](../../../skills/engineering/data/README.md).

| Article | What it covers |
|---|---|
| [Relational Data Modeling](relational_modeling.md) | Keys, relationships, normalization and constraints |
| [SQL Queries](sql_queries.md) | Filtering, joins, grouping, window functions, CTEs, and NULL |
| [Indexes and Query Plans](indexes_and_query_plans.md) | What an index is, when the planner uses one, reading a plan |
| [Transactions and Isolation](transactions_and_isolation.md) | ACID, the anomalies, isolation levels, and lost updates |
| [SQLite](sqlite.md) | When to use it, flexible typing and STRICT, WAL concurrency |
| [Schema Migrations](schema_migrations.md) | Versioned changes to a populated schema, expand-and-contract |
| [Serialization Formats](serialization_formats.md) | JSON, CSV, Protocol Buffers, CBOR, Parquet, and schema evolution |
| [Dates and Time Zones](dates_and_time_zones.md) | UTC, RFC 3339, offsets vs zones, and plain dates |
| [PostgreSQL](postgresql.md) | MVCC, the type system, index types, extensions, and operational traps |
| [Choosing a Data Store](choosing_a_data_store.md) | Relational, document, key-value, wide-column, graph, search, vector |
| [Replication and Partitioning](replication_and_partitioning.md) | Copies for availability/reads vs splitting for size/write-scale |
| [Unicode and Text](unicode_and_text.md) | Code points vs bytes vs graphemes, UTF-8, normalization, the BOM |
