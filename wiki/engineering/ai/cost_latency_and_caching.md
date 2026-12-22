---
title: "Cost, Latency and Caching"
summary: "Why token count and round-trips drive the cost and speed of a model feature, and the levers that help — streaming for perceived latency, prompt caching for a stable prefix, batching, and picking the smallest model that passes your evals."
sensitivity: public
skills:
  - ../../../skills/engineering/ai/build_llm_feature/SKILL.md
external: []
last_verified: 2026-12-11
---

# Cost, Latency and Caching

> **In short:** A model call costs money per token (input and output) and takes time that grows with the tokens generated and the number of round-trips. So the levers are: send fewer tokens, generate fewer, make fewer calls, and reuse work. **Stream** the response to cut *perceived* latency; **cache a stable prompt prefix** to cut cost and time on repeated calls; **batch** offline work; and choose the smallest model that still passes your [evals](evaluating_model_systems.md). Measure actual token usage and tail latency rather than guessing — prices and limits change, so check the provider's current docs.

Cost and latency are the two things that make a demo that works into a product you can afford to run. Both are driven by the same quantity: tokens.

## What you pay for and wait on

- **Cost** is per token, usually priced separately for input and output, and output is typically the dearer side. A long system prompt resent on every turn, or verbose output, is the usual cost sink. (Exact prices move; read the provider's current pricing page rather than hard-coding a number.)
- **Latency** has two parts: *time to first token* (how long before anything comes back) and *time per output token* (how fast it streams). Generation time grows with the number of output tokens, and total wall-clock grows with the number of sequential model calls — an agent that takes ten steps is roughly ten round-trips.

So the four levers are: fewer input tokens, fewer output tokens, fewer calls, and reused work.

## Streaming

Streaming returns tokens as they are produced instead of waiting for the whole response. It does not reduce total time or cost, but it transforms *perceived* latency: the user sees output begin almost immediately. For any user-facing generation of more than a sentence, stream. For machine-to-machine calls where you need the whole result before acting, streaming buys nothing.

## Prompt caching

When many requests share a long, identical prefix — a big system prompt, tool definitions, a document — prompt caching lets the API "resume from specific prefixes in your prompts", which "significantly reduces processing time and costs for repetitive tasks or prompts with consistent elements".[^cache] You opt in by marking a prefix (on Claude, a `cache_control` breakpoint; automatic or explicit).[^cache]

What makes it pay off:
- **Put the stable content first and the variable content last.** Caching works on a prefix, so a stable system prompt + tools at the front, user-specific text at the end, maximises the cached portion.
- **There is a minimum cacheable length**; a prefix shorter than the threshold isn't cached (and no error is raised), so very short prompts don't benefit.[^cache]
- **Cache entries have a lifetime** (short by default, e.g. a few minutes, with longer options);[^cache] a prefix reused within that window is cheap, one reused hours apart is not.
- **Pre-warming** the cache with the system prompt/tools before the first real request lowers first-hit latency (time to first token).[^cache]
- **Check the usage fields** to confirm a request actually hit the cache rather than assuming it did.[^cache]

## Other levers

- **Batch offline work.** If results aren't needed immediately (nightly classification, bulk extraction), a batch path is cheaper than many real-time calls.
- **Shorten the context.** Retrieve only the few relevant chunks rather than stuffing everything in ([retrieval and embeddings](retrieval_and_embeddings.md)); summarise or trim long histories.
- **Cap output.** Set a sane max-tokens and ask for concise or structured output; you pay for every token generated.
- **Right-size the model.** A smaller/faster model that passes your evals beats a larger one you can't afford or wait for. Decide this with evals, not vibes ([evaluating model systems](evaluating_model_systems.md)).
- **Apply ordinary service hygiene** at the boundary: timeouts, bounded retries with backoff, and your own response cache for identical requests ([retries, idempotency and timeouts](../backend/retries_idempotency_and_timeouts.md), [caching](../backend/caching.md)).

## Measure, don't guess

Instrument real token counts (input, output, cached) and latency percentiles per feature. The cost of a model feature is an empirical quantity; a p99 latency and a per-request token count tell you what to optimise and whether a change helped. For the build workflow, see [build an LLM feature](../../../skills/engineering/ai/build_llm_feature/SKILL.md).

## Footnotes

[^cache]: Anthropic, *Prompt caching*, Claude Platform Docs. https://platform.claude.com/docs/en/build-with-claude/prompt-caching (accessed 2026-12-11).
