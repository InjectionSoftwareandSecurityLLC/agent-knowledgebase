---
name: build_llm_feature
description: >
  Build a feature on a language model the maintainer's way: start from evals,
  keep a stable trusted system prompt, treat model output as untrusted, stream
  for UX, and watch tokens. Use when adding any model-backed feature.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/ai/how_language_models_work_for_builders.md
  - ../../../../wiki/engineering/ai/calling_model_apis.md
  - ../../../../wiki/engineering/ai/prompting_and_context.md
  - ../../../../wiki/engineering/ai/tools_and_agents.md
  - ../../../../wiki/engineering/ai/cost_latency_and_caching.md
  - ../../../../wiki/engineering/ai/running_models_locally.md
external: []
last_verified: 2026-12-11
---

# Build an LLM Feature

**Use this when:** adding any feature backed by a language model.

## Rules
- **Write evals before building.** Define measurable success on a held-out set first, so "better" is a number, not a vibe ([write_evals](../write_evals/SKILL.md)).
- **Start with a hosted frontier model** to learn feasibility; right-size down to the cheapest/fastest model that still passes the evals.
- **Keep a stable, trusted system prompt;** treat user input, documents and tool results as untrusted data, marked off from instructions.
- **Treat model output as untrusted:** validate/constrain it (a schema or an action enum) before it drives anything; never `eval`, shell, raw SQL or `innerHTML` it.
- **Verify every model name, price and limit against the provider's current docs** — never state them from memory; they change monthly.
- **Stream** user-facing generation for perceived latency; cap `max_tokens`; ask for concise/structured output.
- **Cache the stable prefix** (system prompt, tools, documents) and put variable text last; confirm cache hits in the usage fields.
- **Apply service hygiene** at the boundary: explicit timeout, bounded retry with backoff, your own response cache for identical requests.
- **Instrument** input/output/cached token counts and p99 latency per feature.

## Steps
1. State the task and write evals with a baseline.
2. Prototype with a capable hosted model; get the prompt and (if needed) tools working.
3. Harden: stable system prompt, untrusted-data framing, output validation, timeouts/retries.
4. Optimise against evals: smallest model that passes, caching, streaming, token caps.
5. Ship behind metrics; watch cost and tail latency; re-run evals on any prompt/model change.

## Decisions
- If the task needs private data or offline/volume economics → consider a local model ([running_models_locally](../../../../wiki/engineering/ai/running_models_locally.md)).
- If the model needs facts it wasn't trained on → retrieval, not a bigger prompt ([build_retrieval](../build_retrieval/SKILL.md)).
- If it can take actions → least privilege + confirmation ([secure_llm_app](../secure_llm_app/SKILL.md)).
- If unsure → grill the maintainer.
