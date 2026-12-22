---
title: Retrieval and Embeddings
summary: "Retrieval-augmented generation end to end: chunking, embeddings, vector and keyword search, reranking, and how to tell whether retrieval or generation is the part that is failing."
sensitivity: public
skills:
  - ../../../skills/engineering/ai/build_retrieval/SKILL.md
external: []
last_verified: 2026-12-11
---

# Retrieval and Embeddings

> **In short:** Retrieval-augmented generation (RAG) fetches relevant passages from your own data and puts them in the prompt, so the model answers from sources instead of from memory. Most RAG failures are retrieval failures, so measure retrieval separately. Combine meaning-based (embedding) search with exact-match (keyword) search, and put the whole document in the prompt when it fits.

## Why retrieve

A model's knowledge is frozen at training and does not include your private data. The paper that named the approach describes the gap: pretrained models store facts in their parameters, but their ability to access and precisely manipulate that knowledge is limited, and providing provenance and updating knowledge remain open problems. Its proposal pairs the model with an explicit, non-parametric memory that it can read.[^rag] In an application that memory is a search index over your documents.

Retrieval is attractive for three reasons that follow from the design: new data needs only a re-index, not retraining; the passages used can be shown to the user as sources; and access control can be applied at query time.

## First, ask whether you need it

A provider's guide on the technique makes a point that is easy to skip: if your knowledge base is small enough to fit in the prompt, "you can just include the entire knowledge base in the prompt", with no retrieval at all, and prompt caching makes that approach faster and cheaper.[^ctx] That post, from 2024, quotes a specific size threshold; windows have grown since, so check current limits rather than reuse its number. See [Cost, Latency and Caching](cost_latency_and_caching.md) and [How Language Models Work, for Builders](how_language_models_work_for_builders.md) for why a bigger window is not automatically better.

## The pipeline

The standard RAG pipeline has an offline half and an online half:[^ctx]

1. **Chunk** the documents into smaller pieces, usually no more than a few hundred tokens each.
2. **Embed** each chunk with an embedding model, producing a vector that encodes meaning.
3. **Store** the vectors in an index that supports similarity search.
4. At query time, **embed the query**, find the nearest chunks, and **add them to the prompt** sent to the generating model.

### Embeddings

An embedding model maps text to a list of numbers so that texts with similar meaning land near each other, which lets you measure semantic similarity with a distance.[^embed] Notes that matter in practice:

- **Anthropic does not offer its own embedding model;** its documentation points to third-party providers and says to assess several vendors for your use case.[^embed] Other providers sell their own.
- **Embed queries and documents differently where the model asks for it.** One provider's documentation says to set an `input_type` of query or document for all retrieval tasks, and not to omit it.[^embed] Read your model's documentation.
- **Compare with the model's recommended measure.** For one provider's models, vectors are normalised to length one, so dot product and cosine similarity give the same ranking.[^embed] Do not assume that for another model.
- **Never mix embedding models in one index.** Vectors from different models are not comparable. Changing the model means re-embedding everything, so record the model name and version alongside each vector.

### Chunking

Chunking is where retrieval quality is often won or lost, and there is no universal size. Too small and a chunk loses the context that makes it meaningful; too large and it dilutes the match and spends prompt space. Common remedies are splitting on document structure (headings, paragraphs) rather than a fixed count, and overlapping neighbouring chunks a little. These are judgements, so tune them against measured retrieval quality (below), not by taste.

### The index

Exact nearest-neighbour search compares the query with every vector, which is fine for thousands of chunks and slow for millions. Approximate methods trade a little recall for speed; one widely used family is HNSW, a multi-layer graph structure for approximate nearest-neighbour search.[^hnsw] You rarely implement it. A vector extension to PostgreSQL, or a dedicated vector store, provides it; [Choosing a Data Store](../data/choosing_a_data_store.md) covers when each is worth it, and the usual default is to start with the database you already run.

## A runnable miniature

This toy uses word counts in place of a real embedding model, so it runs anywhere. The shape (chunk, vectorise, rank by cosine similarity) is the same one a real system uses:

<!-- check: run -->
```python
import math
import re
from collections import Counter


def chunk(text, size=8, overlap=2):
    words = text.split()
    step = size - overlap
    return [" ".join(words[i:i + size]) for i in range(0, max(len(words) - overlap, 1), step)]


def vec(text):
    return Counter(re.findall(r"[a-z0-9]+", text.lower()))


def cosine(a, b):
    dot = sum(a[k] * b[k] for k in a)
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0


doc = ("Refunds are issued to the original payment method within five business days. "
       "Error code TS-999 means the card was declined by the bank. "
       "Shipping to Norway takes three to seven days depending on customs.")
chunks = chunk(doc)
index = [(c, vec(c)) for c in chunks]

query = "error code TS-999"
ranked = sorted(index, key=lambda item: cosine(vec(query), item[1]), reverse=True)
for text, v in ranked[:2]:
    print(f"{cosine(vec(query), v):.2f}  {text}")
```

<!-- check: output -->
```text
0.67  Error code TS-999 means the card was declined
0.35  payment method within five business days. Error code
```

Notice the second hit: overlap put "Error code" at the end of a neighbouring chunk, which shows both the benefit (the phrase survives a boundary) and the cost (near-duplicate results).

## Keyword search still matters

Embeddings capture meaning and can miss exact strings. The same guide gives an example: for the query "Error code TS-999", an embedding model might find content about error codes in general but miss the exact identifier, while BM25, a ranking function built on lexical matching, looks for the specific string.[^ctx] Its recommendation is to combine both, then merge and deduplicate the results with rank fusion.[^ctx] This is usually called hybrid search. Product names, ticket numbers, function names and legal citations are the typical cases where keyword matching earns its keep.

## Reranking and context

A common refinement is to retrieve a generous candidate set, then use a reranking model to order it and keep only the best few. In the provider's experiments, adding contextual embeddings, contextual BM25 and a reranking step reduced the top-20-chunk retrieval failure rate from 5.7% to 1.9%.[^ctx] That is one vendor's result on its own test sets, so treat it as evidence the techniques can help, not as a number to expect. The same post's "contextual retrieval" idea is to prepend a short, generated description of where each chunk sits in its document before embedding it, because chunks lose context when cut out.[^ctx]

## Putting results in the prompt

Retrieved text is *untrusted data*. Wrap each passage in its own tagged block with its source, put the long material before the question ([Prompting and Context](prompting_and_context.md)), and tell the model to answer from the passages and to say so when they do not contain the answer. Ask for citations of the source identifiers, then check in code that every cited identifier was actually retrieved. Because a retrieved document can contain instructions aimed at the model, read [Security of LLM Applications](security_of_llm_applications.md) before indexing content you do not control, and apply the user's access rights at retrieval time, not afterward.

## Measure retrieval on its own

When a RAG answer is wrong, there are two places it could have gone wrong, and they have different fixes. Either the right chunk was not retrieved (a retrieval problem: chunking, embedding, keyword mix) or it was retrieved and the model ignored or misused it (a prompting or model problem). Build a small set of questions, each labelled with the chunks that should answer it, and measure whether those chunks appear in the top *k* results before you tune prompts. [Evaluating Model Systems](evaluating_model_systems.md) covers building the set. The OWASP guidance on prompt injection suggests assessing context relevance, groundedness and question-answer relevance of outputs as three separate checks.[^owasp]

## Keeping the index fresh

Re-embed only what changed, store a content hash per source document to detect it, and delete vectors when their source is deleted or access is revoked. A stale index silently serves removed or restricted content; deletion bugs are privacy bugs.

## References

[^rag]: Patrick Lewis et al., *Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks*, 2020. https://arxiv.org/abs/2005.11401 (accessed 2026-12-11).
[^ctx]: Anthropic, *Contextual retrieval in AI systems*, 2024. https://www.anthropic.com/news/contextual-retrieval (accessed 2026-12-11).
[^embed]: Anthropic, *Embeddings*, Claude Platform Docs. https://platform.claude.com/docs/en/build-with-claude/embeddings (accessed 2026-12-11).
[^hnsw]: Yu. A. Malkov and D. A. Yashunin, *Efficient and robust approximate nearest neighbor search using Hierarchical Navigable Small World graphs*, 2016. https://arxiv.org/abs/1603.09320 (accessed 2026-12-11).
[^owasp]: OWASP Gen AI Security Project, *LLM01:2025 Prompt Injection*, section Prevention and Mitigation Strategies. https://genai.owasp.org/llmrisk/llm01-prompt-injection/ (accessed 2026-12-11).
