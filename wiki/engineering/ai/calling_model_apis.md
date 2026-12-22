---
title: Calling Model APIs
summary: "The shape of a chat-style model API: messages and roles, stateless calls, stop reasons, streaming, token counting, errors and retries. Anthropic's Messages API is the worked example."
sensitivity: public
skills:
  - ../../../skills/engineering/ai/build_llm_feature/SKILL.md
external: []
last_verified: 2026-12-11
---

# Calling Model APIs

> **In short:** A model API takes a list of messages and returns one more. It keeps no conversation for you, so you resend the history each time. The response says why it stopped, and you must handle every reason, not just the happy one. Stream long outputs, count tokens before you send, and treat rate limits and overload as ordinary conditions to retry.

Providers differ in names and details, and those details change often. This page teaches the shape that stays the same and uses Anthropic's Messages API as the concrete example. Model names, prices and limits are deliberately left out: take them from the provider's current model list and pricing page, and keep the model name in configuration, not in code.

## A request, a response

A request names a model, sets a cap on output tokens, and carries a list of messages, each with a role (`user` or `assistant`) and content. A system prompt, tool definitions and other settings ride alongside. By default the Messages API is stateless: "By default, the Messages API is stateless, so you send the full conversation history with each request."[^msgs] To continue a conversation you append the response's content as an assistant message, unchanged, then the next user message.[^msgs]

The assistant content you send back "can hold thinking and tool_use blocks, and during tool use, those blocks must go back as they came".[^msgs] Do not rebuild it from your own summary.

<!-- check: skip: needs API credentials -->
```python
import os

import anthropic

client = anthropic.Anthropic()  # reads the API key from the environment
MODEL = os.environ["MODEL"]  # chosen from the provider's current model list

messages = [{"role": "user", "content": "Name three uses of a hash map."}]
response = client.messages.create(model=MODEL, max_tokens=1024, messages=messages)

messages.append({"role": "assistant", "content": response.content})
messages.append({"role": "user", "content": "Now one downside."})
followup = client.messages.create(model=MODEL, max_tokens=1024, messages=messages)
print(followup.content[0].text)
```

The shape of that call (`client.messages.create` with `model`, `max_tokens`, `messages`) is the one the provider's documentation shows.[^msgs] Keep the key out of source code; see [Secrets Management](../secure_coding/secrets_management.md).

## Stop reasons are part of the contract

Every response carries a stop reason. The common ones are `end_turn` (the model finished), `max_tokens` (it hit your cap), `stop_sequence`, and `tool_use` (it wants you to run a tool); others exist, including a refusal and a paused turn for server-side tools.[^stop][^msgs] Code that reads `content[0].text` and ignores the reason will, sooner or later, treat a truncated or refused answer as a complete one.

- **`max_tokens`:** the response is cut off. Raise the cap or continue the response; never parse it as complete JSON.[^stop]
- **`tool_use`:** run the tool and call again; see [Tools and Agents](tools_and_agents.md).
- **Empty content with `end_turn`:** the documentation says this happens, particularly after tool results, so a loop should not assume text is always present.[^stop]

## Streaming

A long response can take a long time. Streaming sends it as server-sent events as it is generated, so the user sees text early and your connection is not idle. The event flow is `message_start`, then for each content block a `content_block_start`, some `content_block_delta` events and a `content_block_stop`, then `message_delta` and `message_stop`. `ping` events may appear anywhere, and errors can arrive inside the stream.[^stream] Tool arguments stream as `input_json_delta` fragments of partial JSON, so you accumulate the fragments and parse only once the block is complete.[^stream]

This program reassembles a stream from a canned transcript, which shows the bookkeeping the SDKs do for you:

<!-- check: run -->
```python
import json

RAW = """\
event: message_start
data: {"type": "message_start", "message": {"role": "assistant", "content": []}}

event: content_block_start
data: {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}

event: content_block_delta
data: {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Checking"}}

event: ping
data: {"type": "ping"}

event: content_block_delta
data: {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": " the weather."}}

event: content_block_stop
data: {"type": "content_block_stop", "index": 0}

event: content_block_start
data: {"type": "content_block_start", "index": 1, "content_block": {"type": "tool_use", "id": "t1", "name": "get_weather", "input": {}}}

event: content_block_delta
data: {"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": "{\\"city\\": \\"Os"}}

event: content_block_delta
data: {"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": "lo\\"}"}}

event: content_block_stop
data: {"type": "content_block_stop", "index": 1}

event: message_delta
data: {"type": "message_delta", "delta": {"stop_reason": "tool_use"}}

event: message_stop
data: {"type": "message_stop"}
"""


def events(raw):
    for chunk in raw.strip().split("\n\n"):
        data = [ln[5:].strip() for ln in chunk.splitlines() if ln.startswith("data:")]
        if data:
            yield json.loads("".join(data))


blocks, stop_reason = {}, None
for ev in events(RAW):
    kind = ev["type"]
    if kind == "content_block_start":
        blocks[ev["index"]] = {**ev["content_block"], "_json": ""}
    elif kind == "content_block_delta":
        delta, block = ev["delta"], blocks[ev["index"]]
        if delta["type"] == "text_delta":
            block["text"] += delta["text"]
        elif delta["type"] == "input_json_delta":
            block["_json"] += delta["partial_json"]
    elif kind == "content_block_stop":
        block = blocks[ev["index"]]
        if block["type"] == "tool_use":
            block["input"] = json.loads(block.pop("_json"))  # parse only when complete
        else:
            block.pop("_json")
    elif kind == "message_delta":
        stop_reason = ev["delta"].get("stop_reason")

print(stop_reason)
for i in sorted(blocks):
    print(i, blocks[i])
```

<!-- check: output -->
```text
tool_use
0 {'type': 'text', 'text': 'Checking the weather.'}
1 {'type': 'tool_use', 'id': 't1', 'name': 'get_weather', 'input': {'city': 'Oslo'}}
```

In real code use the SDK's streaming helper (the documentation shows `client.messages.stream(...)` with `stream.text_stream` and `stream.get_final_message()`).[^stream] Two traps: an error can arrive after the HTTP 200 has already been returned, so a stream handler needs an error path.[^errors]

## Count tokens before you send

Context, cost and rate limits are all measured in tokens. A token-counting endpoint returns the input count for a prepared request without running it. The count is an estimate that can differ slightly from the billed figure, and it is specific to the model you pass, so count with the model you will call.[^tokcount] After a call, the `usage` field reports what was actually used, and with prompt caching the input is split across several counters; see [Cost, Latency and Caching](cost_latency_and_caching.md).[^ctxwin]

## Errors, rate limits and retries

The API uses ordinary HTTP status codes with a typed error body. The ones that matter in practice are 400 (a bad request, which can also be returned when a spend limit you set is reached), 429 (a rate limit), 5xx, and 529 (the API is temporarily overloaded).[^errors] Every response has a `request-id` header; log it, because support needs it.[^errors]

Retry what is transient and nothing else. The official SDKs retry connection errors, timeouts, and the statuses 408, 409, 429 and 500 and above, honouring a `retry-after` header when present and otherwise backing off exponentially.[^errors] One trap: a 429 caused by a spend cap has no `retry-after` header and keeps failing until access resumes, so an unbounded retry loop on it never ends.[^errors] Rate limits use a token-bucket algorithm, meaning capacity replenishes continuously rather than resetting at fixed intervals.[^rate] For the general rules (backoff with jitter, idempotency, timeouts) see [Retries, Idempotency and Timeouts](../backend/retries_idempotency_and_timeouts.md), and for protecting your own service see [Rate Limiting and Load Shedding](../backend/rate_limiting_and_load_shedding.md).

## Batch, when nobody is waiting

For large volumes of work with no user waiting, a batch endpoint processes requests asynchronously at lower cost. The provider's page describes processing within a 24-hour window, with most batches finishing sooner, and states the current discount.[^batch] Use it for evaluations, backfills and bulk classification.

## Provider portability

Provider APIs differ in names and fields, so code written against one SDK does not move for free. If you may switch, keep one thin function that takes your own message type and returns your own result type, and put the provider-specific code behind it. A framework that hides the differences is a choice with its own cost; the agent-building guidance linked from [Tools and Agents](tools_and_agents.md) suggests starting with direct API calls.[^agents]

## References

[^msgs]: Anthropic, *Using the Messages API*, Claude Platform Docs. https://platform.claude.com/docs/en/build-with-claude/working-with-messages (accessed 2026-12-11).
[^stop]: Anthropic, *Stop reasons and fallback*, Claude Platform Docs. https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons (accessed 2026-12-11).
[^stream]: Anthropic, *Streaming messages*, Claude Platform Docs. https://platform.claude.com/docs/en/build-with-claude/streaming (accessed 2026-12-11).
[^tokcount]: Anthropic, *Token counting*, Claude Platform Docs. https://platform.claude.com/docs/en/build-with-claude/token-counting (accessed 2026-12-11).
[^ctxwin]: Anthropic, *Context windows*, Claude Platform Docs. https://platform.claude.com/docs/en/build-with-claude/context-windows (accessed 2026-12-11).
[^errors]: Anthropic, *Claude API errors*, Claude Platform Docs. https://platform.claude.com/docs/en/api/errors (accessed 2026-12-11).
[^rate]: Anthropic, *Rate limits*, Claude Platform Docs. https://platform.claude.com/docs/en/api/rate-limits (accessed 2026-12-11).
[^batch]: Anthropic, *Batch processing*, Claude Platform Docs. https://platform.claude.com/docs/en/build-with-claude/batch-processing (accessed 2026-12-11).
[^agents]: Anthropic, *Building effective agents*, 2024. https://www.anthropic.com/engineering/building-effective-agents (accessed 2026-12-11).
