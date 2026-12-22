---
title: Tools and Agents
summary: "How tool calling works, why an agent is a loop, and how to build one that stops, recovers from errors and stays within safe limits."
sensitivity: public
skills:
  - ../../../skills/engineering/ai/build_llm_feature/SKILL.md
  - ../../../skills/engineering/ai/secure_llm_app/SKILL.md
external: []
last_verified: 2026-12-11
---

# Tools and Agents

> **In short:** A model cannot run anything. With tool use it emits a structured request, your code runs it, and the result goes back into the conversation. An agent is that exchange in a loop. Build the loop with a turn limit, return tool errors to the model as data, keep tools few and well described, and give each one the least authority that does the job.

## What tool use is

Tool use, also called function calling, lets the model ask for functions you define. The provider's concept page describes it as a contract: you specify the operations and the shape of their inputs and outputs, and the model decides when and how to call them. "The model never runs anything on its own": it emits a structured request, and your code (or the provider's servers) runs the operation and returns the result.[^how]

Tools differ mainly by where the code runs:[^how]

| Kind | Who runs it | You write |
|---|---|---|
| Your own tools | Your application | The schema, the code, the loop |
| Provider-schema client tools (shell, file editor, and similar) | Your application | The execution; the schema is supplied |
| Server tools (web search, code execution, and similar) | The provider | Almost nothing; you enable the tool and read the result |

Everything below concerns tools you run yourself, because that is where your design decisions and your risk are.

## The loop

For client-run tools the application drives a loop keyed on the stop reason. Send the request with the tools and the user message. If the response's stop reason is `tool_use`, run each requested tool, send the outputs back as `tool_result` blocks in a new user message, and repeat. Any other stop reason ends the loop.[^how]

Formatting rules matter, and getting them wrong produces an API error: result blocks must immediately follow the assistant message that called the tools, and within the user message the `tool_result` blocks must come first, with any text after them.[^handle] Each result carries the `tool_use_id` of the call it answers, and an optional `is_error` flag to say the tool failed or the call was invalid.[^handle]

This program is a complete loop with a scripted stand-in for the model, so it runs without credentials. Watch the first call fail, the error reach the "model" as data, and the second call succeed:

<!-- check: run -->
```python
import json

MAX_TURNS = 5


def get_weather(city):
    data = {"Oslo": "2 C, snow"}
    if city not in data:
        raise ValueError(f"unknown city {city!r}; try one of {sorted(data)}")
    return data[city]


TOOLS = {"get_weather": get_weather}


def scripted_model(messages):
    """Stands in for a model call. Returns the same shape a Messages response has."""
    results = [b for m in messages if m["role"] == "user" and isinstance(m["content"], list)
               for b in m["content"] if b["type"] == "tool_result"]
    if not results:
        return {"stop_reason": "tool_use", "content": [
            {"type": "tool_use", "id": "t1", "name": "get_weather", "input": {"city": "Bergen"}}]}
    if results[-1].get("is_error"):  # the model sees the error text and corrects itself
        return {"stop_reason": "tool_use", "content": [
            {"type": "tool_use", "id": "t2", "name": "get_weather", "input": {"city": "Oslo"}}]}
    return {"stop_reason": "end_turn", "content": [
        {"type": "text", "text": "Oslo: " + results[-1]["content"]}]}


def run(question):
    messages = [{"role": "user", "content": question}]
    for turn in range(MAX_TURNS):
        reply = scripted_model(messages)
        messages.append({"role": "assistant", "content": reply["content"]})
        if reply["stop_reason"] != "tool_use":
            return reply["content"][0]["text"]
        results = []
        for block in reply["content"]:
            if block["type"] != "tool_use":
                continue
            try:
                out = TOOLS[block["name"]](**block["input"])
                results.append({"type": "tool_result", "tool_use_id": block["id"], "content": out})
            except Exception as exc:  # report failures to the model instead of crashing the loop
                results.append({"type": "tool_result", "tool_use_id": block["id"],
                                "content": str(exc), "is_error": True})
        messages.append({"role": "user", "content": results})
        print(f"turn {turn}: {json.dumps(results[0])}")
    raise RuntimeError("turn limit reached")


print(run("Weather in Bergen?"))
```

<!-- check: output -->
```text
turn 0: {"type": "tool_result", "tool_use_id": "t1", "content": "unknown city 'Bergen'; try one of ['Oslo']", "is_error": true}
turn 1: {"type": "tool_result", "tool_use_id": "t2", "content": "2 C, snow"}
Oslo: 2 C, snow
```

Real code replaces `scripted_model` with an API call that passes the `tools` list, and needs to handle the other stop reasons (a `max_tokens` cut-off in the middle of a tool call, a refusal). The provider's documentation also describes an SDK tool runner that runs the tools and sends the results back for you.[^overview]

## Designing tools

The provider's guidance says detailed descriptions are by far the most important factor in tool performance. A good description explains what the tool does, when to use it, what data it returns, and what each parameter means.[^define] Beyond that:

- **Few, distinct tools.** Overlapping tools make the model choose between near-identical options. Merge them or make the difference explicit in the descriptions. (This is a judgement, not a measured rule.)
- **Make misuse hard.** Use enumerations and required fields in the input schema, and validate again in code: the model's arguments are untrusted input, however well-behaved the model is. The provider also offers a strict mode that makes tool calls match the schema.[^overview]
- **Return what the model needs, briefly.** A result that dumps a megabyte of JSON fills the context window ([Prompting and Context](prompting_and_context.md)). Return the relevant fields with enough identity to follow up.
- **Make errors instructive.** The error message in the loop above names the valid options, so the next call can succeed. The Model Context Protocol draws the same line: input validation and business-logic failures are returned as results the model can use to correct itself, while a malformed request is a protocol-level error.[^mcptools]
- **Prefer idempotent tools,** or give side-effecting ones an idempotency key, because a loop will sometimes repeat a call. See [Retries, Idempotency and Timeouts](../backend/retries_idempotency_and_timeouts.md).

Another design test from the provider: if you are writing a regex to pull a decision out of model prose, that decision should have been a tool call.[^how]

## Workflows and agents

Anthropic's engineering guide separates two things. Workflows are systems where models and tools are orchestrated through predefined code paths. Agents are systems where the model dynamically directs its own process and tool use.[^agents] Its advice is to find "the simplest solution possible, and only increasing complexity when needed", noting that agentic systems often trade latency and cost for better task performance.[^agents]

The guide describes agents as "typically just LLMs using tools based on environmental feedback in a loop", and stresses that at each step the agent needs ground truth from the environment, such as tool results or code execution, to judge its progress. It recommends stopping conditions such as a maximum number of iterations, and pauses for human feedback at checkpoints.[^agents] The post itself notes that much of the tooling landscape it describes has changed since December 2024, so read its patterns as older than its examples.[^agents]

Choosing between them is a judgement:

| Use a fixed workflow when | Use an agent loop when |
|---|---|
| The steps are known in advance | The steps depend on what is found along the way |
| You need predictability and an audit trail | Flexibility is worth less predictability |
| Latency and cost must be bounded tightly | The task is open-ended, with a human or a check at the end |

A chain of fixed prompts with a programmatic check between steps is a documented pattern, and is much easier to test.[^agents]

## Limits every agent loop needs

- **A turn limit** (the `MAX_TURNS` above) and a total token or cost ceiling per task. A loop that never stops is also a bill that never stops.
- **A timeout per tool call,** and a cap on result size.
- **A stop on repeated identical calls,** which usually means the agent is stuck.
- **Human approval for irreversible actions.** Excessive agency is a named risk in the OWASP list for LLM applications, with root causes of excessive functionality, excessive permissions and excessive autonomy.[^owasp6] Sending money, deleting data and emailing people belong behind a confirmation. See [Security of LLM Applications](security_of_llm_applications.md).
- **A log of every call and result,** so a bad run can be replayed.

## Multi-agent systems

Splitting work between several model instances (a planner and workers, say) adds cost and failure modes, and each hand-off is another place for context to be lost. The guide's advice to start simple applies with more force here. If you do split, give each agent only the tools and context its part needs, and pass results between them as structured data you can validate. For the full trade-offs, brief design, verification patterns, and security boundaries, see [Subagent Architecture](subagent_architecture.md).

## Further reading

- Anthropic, [*How tool use works*](https://platform.claude.com/docs/en/agents-and-tools/tool-use/how-tool-use-works): the loop and where tools run.
- Anthropic, [*Building effective agents*](https://www.anthropic.com/engineering/building-effective-agents): the workflow patterns and the agent-computer interface.
- [Model Context Protocol](model_context_protocol.md): a standard way to offer tools to many applications.

## References

[^how]: Anthropic, *How tool use works*, Claude Platform Docs. https://platform.claude.com/docs/en/agents-and-tools/tool-use/how-tool-use-works (accessed 2026-12-11).
[^handle]: Anthropic, *Handle tool calls*, Claude Platform Docs. https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls (accessed 2026-12-11).
[^overview]: Anthropic, *Tool use with Claude*, Claude Platform Docs. https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview (accessed 2026-12-11).
[^define]: Anthropic, *Define tools*, Claude Platform Docs. https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools (accessed 2026-12-11).
[^mcptools]: Model Context Protocol, *Tools*, Specification version 2026-07-28, section Error Handling. https://modelcontextprotocol.io/specification/2026-07-28/server/tools (accessed 2026-12-11).
[^agents]: Anthropic, *Building effective agents*, 2024. https://www.anthropic.com/engineering/building-effective-agents (accessed 2026-12-11).
[^owasp6]: OWASP Gen AI Security Project, *LLM06:2025 Excessive Agency*. https://genai.owasp.org/llmrisk/llm062025-excessive-agency/ (accessed 2026-12-11).
