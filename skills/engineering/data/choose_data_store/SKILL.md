---
name: choose_data_store
description: >
  Choose where to store data by its model and access pattern, defaulting to a
  relational database and moving off only for a named need. Use when starting a
  project or adding a store, or when someone proposes "we need NoSQL".
sensitivity: public
wiki:
  - ../../../../wiki/engineering/data/choosing_a_data_store.md
  - ../../../../wiki/engineering/data/replication_and_partitioning.md
external: []
last_verified: 2026-12-11
---

# Choose a Data Store

**Use this when:** starting a project, adding a store, or evaluating a proposal to introduce a new kind of database.

## Rules
- **Default to a relational database** (PostgreSQL). Use it until you can name the specific need it can't serve well.
- **Before adding any store, check whether PostgreSQL already does it:** `jsonb` for documents, built-in full-text search, `pgvector` for similarity. A feature inside the existing database beats a new database for that feature.
- **Match the store to the access pattern, not the hype:**
  - Cache / sessions / counters / queues, fast and ephemeral → key-value (Redis).
  - Records read and written whole, varying schema → document (or a `jsonb` column).
  - Massive writes with lookups known in advance, horizontal scale → wide-column (accepting no joins, no cross-partition transactions).
  - Deep relationship traversal is the core question → graph.
  - Full-text relevance / ranking / facets → search engine (usually a secondary index, not the system of record).
  - Nearest-neighbour over embeddings → vector (prefer `pgvector` in your SQL DB).
- **Keep the system of record transactional.** Search and analytics stores are fed from it, not the authoritative copy.
- **Every extra store is operational cost** — to run, back up, secure and keep consistent. Count that against the feature it adds.
- **Scale one store before splitting it:** replication for availability and reads; partitioning/sharding only when one machine can't hold or write the data ([replication and partitioning](../../../../wiki/engineering/data/replication_and_partitioning.md)).

## Steps
1. Write down the data's shape and the real queries (not imagined ones).
2. Try to satisfy them in PostgreSQL, including `jsonb`/full-text/`pgvector`.
3. Only if a named need remains, pick the family above that serves it; justify the new store by that need.
4. Decide what the system of record is; make any other store a derived/secondary copy fed from it.

## Decisions
- If the pitch is "we need NoSQL" with no named need → stay relational; ask which single feature is missing.
- If one feature is missing and PostgreSQL has it → use that, not a new database.
- If unsure → grill the maintainer.
