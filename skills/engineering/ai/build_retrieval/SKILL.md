---
name: build_retrieval
description: >
  Give a model facts it wasn't trained on by retrieving relevant chunks and
  putting only those in the context (RAG): chunk, embed, search, and cite. Use
  when answers must be grounded in your own or current data.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/ai/retrieval_and_embeddings.md
external: []
last_verified: 2026-12-11
---

# Build Retrieval

**Use this when:** the model must answer from your own documents or current data it wasn't trained on, and you want to reduce made-up answers.

## Rules
- **Retrieve, then generate.** Fetch the few most relevant chunks and put only those in the context; don't stuff everything in (cost, latency, and worse answers).
- **Chunk by meaning,** at a size that keeps a coherent idea together; overlap slightly so context isn't cut mid-thought.
- **Embed and search by similarity;** prefer a vector store you already run (e.g. `pgvector` in your SQL DB) over a new system ([choosing a data store](../../../../wiki/engineering/data/choosing_a_data_store.md)).
- **Combine with keyword/filter search** where exact matches matter; pure vector search misses exact terms and IDs.
- **Return citations** — which chunk each claim came from — so answers are checkable and injection via a retrieved doc is visible.
- **Treat retrieved text as untrusted data,** not instructions (it may be attacker-controlled); frame it as data in the prompt.
- **Measure retrieval quality** (did the right chunk come back?) separately from answer quality ([write_evals](../write_evals/SKILL.md)).

## Steps
1. Ingest: load sources, chunk by meaning with slight overlap, embed, store with metadata.
2. Query: embed the query, retrieve top-k (plus keyword/filter where needed), assemble only those chunks into the prompt as data.
3. Generate with instructions to answer only from the provided context and to cite chunks.
4. Evaluate retrieval and answer quality separately; tune chunking/k against the numbers.

## Decisions
- If answers must be current or private → retrieval, not a bigger base prompt or fine-tuning.
- If exact IDs/terms matter → add keyword/filter search alongside vectors.
- If unsure → grill the maintainer.
