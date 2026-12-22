---
title: How Language Models Work, for Builders
summary: The parts of a language model that change how you build with it. Tokens, the context window, next-token prediction, sampling, and why outputs vary.
sensitivity: public
skills:
  - ../../../skills/engineering/ai/build_llm_feature/SKILL.md
external: []
last_verified: 2026-12-11
---

# How Language Models Work, for Builders

> **In short:** A language model reads a sequence of tokens and produces a probability for each possible next token. A program picks one, appends it, and repeats. Everything a builder cares about follows from that loop: the model sees only what is in its context window, it has no memory between calls, its output is sampled and so can vary, and it is trained on text, not on facts about your system.

You do not need the mathematics to build with a model. You do need a working picture of what a call does, because most surprises (cut-off answers, forgotten instructions, bills that grow with every turn) come from that picture being wrong.

## Tokens, not characters

Models do not read characters or words. Text is first split into *tokens*, chunks drawn from a fixed vocabulary. A common technique, byte-pair encoding, builds that vocabulary by merging frequent character sequences, so common words are one token and rare ones are several.[^bpe] Each model family has its own tokenizer, and a new generation can change it. One provider's documentation notes that a tokenizer change made the same prompt count roughly 30 percent higher, and warns against reusing token counts measured on an older model.[^tokcount]

What follows for builders:

- **Limits and prices are in tokens.** Context size, output caps, rate limits and billing all count tokens, not characters or words.
- **Count, don't guess.** Use the provider's token-counting endpoint or the usage figures in each response. Token counting on that provider is free to use but has its own request-rate limits.[^tokcount]
- **Measure your real inputs.** Token counts depend on the content and the tokenizer, so count samples of what your users actually send.

## The model predicts the next token

The model architecture used by today's large language models, the Transformer, was introduced as a network "based solely on attention mechanisms".[^attn] Attention lets each position in the input look at every other position when computing what comes next. You can treat the model as a function from a token sequence to a probability distribution over the next token.

Generation is a loop: compute the distribution, choose a token, append it, repeat until the model emits an end marker or hits your `max_tokens` cap. This explains three things:

1. **Output is built left to right.** The model cannot go back and edit. A wrong early token shapes everything after it.
2. **Output length costs time.** Each new token is another pass, so latency grows with the number of tokens generated.
3. **A cut-off answer is a normal result.** If the cap is reached first, the response ends mid-sentence and the API reports why in a stop reason.[^stop]

## Sampling is why output varies

*Choose a token* is not always *take the most likely one*. Many APIs let you scale the distribution before sampling: a lower temperature sharpens it, a higher one flattens it.

<!-- check: run -->
```python
import math


def softmax(logits, temperature=1.0):
    scaled = [x / temperature for x in logits]
    top = max(scaled)
    exps = [math.exp(x - top) for x in scaled]
    total = sum(exps)
    return [e / total for e in exps]


# Made-up scores for four candidate next tokens.
tokens = ["the", "a", "cat", "zebra"]
logits = [3.0, 2.5, 1.0, -1.0]

for t in (0.5, 1.0, 2.0):
    probs = softmax(logits, t)
    row = ", ".join(f"{tok}={p:.2f}" for tok, p in zip(tokens, probs))
    print(f"temperature {t}: {row}")
```

<!-- check: output -->
```text
temperature 0.5: the=0.72, a=0.27, cat=0.01, zebra=0.00
temperature 1.0: the=0.57, a=0.34, cat=0.08, zebra=0.01
temperature 2.0: the=0.44, a=0.34, cat=0.16, zebra=0.06
```

Which sampling settings a model accepts differs by provider and by model, and it changes between generations; read the current API reference for the model you call rather than assuming a setting exists. The design consequence holds regardless: **the same prompt can produce different outputs**, so a test that compares output to one exact string will be flaky, and a system that needs a stable shape should ask for a structured format and check it (see [Evaluating Model Systems](evaluating_model_systems.md)).

## The context window is all the model sees

The context window is everything the model can refer to when generating, including its own response. It is a working memory, not the training data.[^ctxwin] Three practical rules:

- **Nothing persists between calls by default.** The Messages API of one major provider is stateless: you send the full conversation history with each request.[^msgs] Whatever the model should "remember" must be in the request.
- **Everything counts.** System prompt, every earlier message, tool results, documents, tool definitions and the output being generated all use the window.[^ctxwin]
- **More is not better.** The same documentation says accuracy and recall degrade as the token count grows, a phenomenon it names *context rot*.[^ctxwin] A research paper on long-context use found that performance can degrade significantly when the position of the relevant information changes, and was often best when relevant information was at the start or end of the input.[^lost] Treat a large window as capacity you can use, not as a reason to fill it.

Window sizes differ by model and grow over time, so do not hard-code one; read it from the provider's current model list.[^ctxwin]

## What the model knows

A model's knowledge comes from training data up to a cutoff date, stored implicitly in its weights. Three consequences:

- **It does not know recent events or your private data.** Supplying them in the prompt, by retrieval or by a tool call, is the usual fix. See [Retrieval and Embeddings](retrieval_and_embeddings.md) and [Tools and Agents](tools_and_agents.md).
- **It can produce fluent text that is wrong.** The retrieval-augmented generation paper states the problem plainly: models store knowledge in their parameters, but their ability to access and precisely manipulate it is limited, and providing provenance for their decisions and updating their knowledge remain open problems.[^rag] A builder's answer is to ground outputs in sources you can show and to evaluate.
- **Updating means changing the input, not the model.** You cannot "teach" a hosted model a fact by telling it once; the next call starts clean.

## What you control

When you call a hosted model you control the input (prompt, context, tools) and sometimes a small set of settings. You do not control the training. When you run an open model yourself (see [Running Models Locally](running_models_locally.md)) you also choose which variant and which numeric precision to use.

## Worked rule of thumb

Before building, answer four questions about your feature:

| Question | Why it matters |
|---|---|
| What goes in the window, in what order? | Cost, latency, and whether the model has what it needs |
| What happens when the answer is cut off or refused? | Truncation and refusals are normal responses, not exceptions |
| What does a wrong answer cost? | Decides how much checking, human review and evaluation you need |
| Which parts must be deterministic code? | Arithmetic, lookups, permissions and anything audited belong in code, with the model choosing among them |

For estimating how often a sampled system will be right, and how many test cases you need to tell, see [Probability and Estimation for Engineers](../fundamentals/probability_and_estimation_for_engineers.md).

## Further reading

- Vaswani et al., [*Attention Is All You Need*](https://arxiv.org/abs/1706.03762): the Transformer paper.
- Anthropic, [*Context windows*](https://platform.claude.com/docs/en/build-with-claude/context-windows): how the window fills and what to do when it is nearly full.

## References

[^bpe]: Rico Sennrich, Barry Haddow and Alexandra Birch, *Neural Machine Translation of Rare Words with Subword Units*, 2015. https://arxiv.org/abs/1508.07909 (accessed 2026-12-11).
[^tokcount]: Anthropic, *Token counting*, Claude Platform Docs. https://platform.claude.com/docs/en/build-with-claude/token-counting (accessed 2026-12-11).
[^attn]: Ashish Vaswani et al., *Attention Is All You Need*, 2017. https://arxiv.org/abs/1706.03762 (accessed 2026-12-11).
[^stop]: Anthropic, *Stop reasons and fallback*, Claude Platform Docs. https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons (accessed 2026-12-11).
[^ctxwin]: Anthropic, *Context windows*, Claude Platform Docs. https://platform.claude.com/docs/en/build-with-claude/context-windows (accessed 2026-12-11).
[^msgs]: Anthropic, *Using the Messages API*, Claude Platform Docs. https://platform.claude.com/docs/en/build-with-claude/working-with-messages (accessed 2026-12-11).
[^lost]: Nelson F. Liu et al., *Lost in the Middle: How Language Models Use Long Contexts*, 2023. https://arxiv.org/abs/2307.03172 (accessed 2026-12-11).
[^rag]: Patrick Lewis et al., *Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks*, 2020. https://arxiv.org/abs/2005.11401 (accessed 2026-12-11).
