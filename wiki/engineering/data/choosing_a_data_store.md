---
title: Choosing a Data Store
summary: A map of the main data-store families — relational, document, key-value, wide-column, graph, search and vector — by the data model and access pattern each is built for, and the default of starting relational until a real need pushes you off it.
sensitivity: public
skills:
  - ../../../skills/engineering/data/choose_data_store/SKILL.md
external: []
last_verified: 2026-12-11
---

# Choosing a Data Store

> **In short:** Pick a store by its **data model** and **access pattern**, not by what's fashionable. A relational database ([PostgreSQL](postgresql.md)) is the right default for most applications: it enforces structure, does transactions and joins, and now also does JSON, full-text and vector search. Move off it only for a concrete need its model can't serve well — caching and ephemeral state (key-value), massive write-scale with simple lookups (wide-column), relationship traversal (graph), full-text relevance (search), or similarity over embeddings (vector). Most "we need NoSQL" is really "we need one feature", and often that feature now lives inside PostgreSQL.

The families below differ mainly in the shape of data they store and the queries they make cheap. Each cites its own documentation for its model.

## Relational — the default

Tables of typed rows with keys, constraints and joins, queried in SQL, with ACID transactions. It enforces structure in the database and expresses relationships directly ([relational modeling](relational_modeling.md), [SQL queries](sql_queries.md), [transactions and isolation](transactions_and_isolation.md)). Start here unless you can name why it won't work. Modern PostgreSQL also covers several needs below — `jsonb`, full-text search, and vector search via an extension — so *I need documents or vectors* does not by itself mean a new database.

## Document

Stores records as self-contained documents rather than rows across tables. MongoDB "stores data records as BSON documents", a "binary representation of JSON documents",[^mongo] where a field's value "can be any of the BSON data types, including other documents, arrays, and arrays of documents".[^mongo2] Good when records are naturally nested and mostly read and written whole (a product with its variants, a page with its blocks), and the schema varies between records. The cost: joins across documents and multi-document consistency are weaker than relational — and a relational `jsonb` column covers many document use cases without giving up SQL. Watch the limits: MongoDB caps a document at 16 MiB.[^mongo3]

## Key-value

A dictionary at scale: a key maps to a value, with get/set the primary operations. Redis is "a data structure server"[^redis] holding native types (strings, hashes, lists, sets, sorted sets, streams) in memory. The natural fit is caching, sessions, rate-limiter counters, queues and leaderboards — state that must be fast and is often ephemeral. The cost: no rich queries; you can only find data by a key you chose in advance, so the access pattern must be known up front. (Being in-memory, durability is a configuration choice, not a given.)

## Wide-column

Rows keyed by a partition key, with flexible columns, built to scale writes across many machines. Cassandra "implements a partitioned wide-column storage model with eventually consistent semantics";[^cass] every row carries a partition key that names "the node in a cluster where the row is stored",[^cass2] and "[a]ll performant queries supply the partition key".[^cass3] Good for huge write volumes with known lookup patterns (time-series, event logs, per-user feeds). The cost is severe and deliberate: it does not offer "Cross-partition transactions", "Distributed joins", or "Foreign keys or referential integrity".[^cass4] You design the tables around the exact queries you'll run; ad-hoc querying is not what it's for.

## Graph

Data as entities and the connections between them. Neo4j "stores data as nodes, relationships, and properties instead of in tables or documents",[^neo] where a relationship has a start node, an end node and a type, and "[n]odes can have multiple relationships of various types without sacrificing performance".[^neo2] The fit is problems where the *connections* are the point and you traverse them many hops deep: social graphs, fraud rings, recommendations, dependency and access graphs. In a relational database the same questions become ever-deeper self-joins; a graph store makes traversal the cheap operation. The cost: a specialised store to run, and less suited to aggregate reporting over all rows.

## Search

An engine built for full-text relevance, not exact lookup. Elasticsearch serializes data as JSON documents and, behind the scenes, "divides each index into shards and distributes them across the nodes",[^es] with mappings that "control how data is indexed and queried".[^es2] It answers *which documents best match these words*, with ranking, fuzzy matching, highlighting and facets. The fit is user-facing search and log analytics. It is usually a *secondary* store fed from your primary database, not the system of record — keep the authoritative copy in a transactional store and index into search. (For many apps PostgreSQL's own full-text search is enough and avoids a second system.)

## Vector

Stores high-dimensional embeddings and finds the nearest ones — the retrieval layer behind semantic search and RAG. pgvector adds to PostgreSQL "exact and approximate nearest neighbor search"[^pgv] over embeddings, queried by distance operators. The fit is *find the most similar items* where similarity is captured by a model's embedding rather than keywords. Because pgvector lives inside PostgreSQL you can "[s]tore your vectors with the rest of your data",[^pgv2] avoiding a separate vector database for most workloads; dedicated vector stores earn their place mainly at very large scale or with specialised indexing needs.

## How to choose

| Need | Family | Note |
|---|---|---|
| General application data, relationships, transactions | Relational | The default |
| Nested records read/written whole, varying schema | Document | Or a `jsonb` column |
| Fast ephemeral state, cache, counters, queues | Key-value | Access pattern known up front |
| Massive writes, known lookups, horizontal scale | Wide-column | No joins / cross-partition transactions |
| Deep relationship traversal | Graph | When connections are the question |
| Full-text relevance, ranking, facets | Search | Usually a secondary index |
| Similarity over embeddings | Vector | Often an extension in your SQL DB |

Two rules carry most of the weight. **Start relational and move off it only for a named need** — and first check whether PostgreSQL already serves that need (`jsonb`, full-text, pgvector). **Running more stores costs more than running one**: every extra store is another thing to operate, back up, secure and keep consistent, so a feature inside your existing database usually beats a new database for that feature. On scaling one store across machines, see [replication and partitioning](replication_and_partitioning.md).

## Footnotes

[^mongo]: MongoDB, Inc., *MongoDB Manual*, "Documents", Note on BSON. https://www.mongodb.com/docs/manual/core/document/ (accessed 2026-12-11).
[^mongo2]: *MongoDB Manual*, "Documents", Document Structure. https://www.mongodb.com/docs/manual/core/document/ (accessed 2026-12-11).
[^mongo3]: *MongoDB Manual*, "Documents", Document Size Limit. https://www.mongodb.com/docs/manual/core/document/ (accessed 2026-12-11).
[^redis]: Redis Ltd., *Redis Documentation*, "Understand Redis data types". https://redis.io/docs/latest/develop/data-types/ (accessed 2026-12-11).
[^cass]: The Apache Cassandra project, *Cassandra Documentation*, Architecture: Overview. https://cassandra.apache.org/doc/latest/cassandra/architecture/overview.html (accessed 2026-12-11).
[^cass2]: *Cassandra Documentation*, Architecture: Overview (Partition). https://cassandra.apache.org/doc/latest/cassandra/architecture/overview.html (accessed 2026-12-11).
[^cass3]: *Cassandra Documentation*, Architecture: Overview (performant queries). https://cassandra.apache.org/doc/latest/cassandra/architecture/overview.html (accessed 2026-12-11).
[^cass4]: *Cassandra Documentation*, Architecture: Overview (operations not provided). https://cassandra.apache.org/doc/latest/cassandra/architecture/overview.html (accessed 2026-12-11).
[^neo]: Neo4j, Inc., *Neo4j Getting Started*, "What is a graph database". https://neo4j.com/docs/getting-started/graph-database/ (accessed 2026-12-11).
[^neo2]: *Neo4j Getting Started*, "What is a graph database" (relationships). https://neo4j.com/docs/getting-started/graph-database/ (accessed 2026-12-11).
[^es]: Elasticsearch B.V., *Elastic Docs*, "Elasticsearch index fundamentals". https://www.elastic.co/docs/manage-data/data-store/index-basics (accessed 2026-12-11).
[^es2]: *Elastic Docs*, "Elasticsearch index fundamentals" (Mappings). https://www.elastic.co/docs/manage-data/data-store/index-basics (accessed 2026-12-11).
[^pgv]: pgvector contributors, *pgvector*, repository README. https://github.com/pgvector/pgvector (accessed 2026-12-11).
[^pgv2]: pgvector contributors, *pgvector*, repository README (store with your data). https://github.com/pgvector/pgvector (accessed 2026-12-11).
