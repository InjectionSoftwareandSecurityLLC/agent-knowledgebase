---
sensitivity: public
---

# AI

Building features on language models as an application engineer: how models
behave, how to call them, prompt and ground them, let them use tools, evaluate
them, secure them, and control their cost — plus running open models locally and
the basics of training your own. The matching how-to skills are in
[skills/engineering/ai](../../../skills/engineering/ai/README.md). Model names,
prices and limits move monthly; this domain keeps those behind citations — check
the provider's current docs. Offensive techniques against models live in the
security domain.

| Article | What it covers |
|---|---|
| [How Language Models Work for Builders](how_language_models_work_for_builders.md) | Tokens, context window, sampling, why fluent output can be wrong |
| [Calling Model APIs](calling_model_apis.md) | Messages, roles, stateless requests, streaming, tool use, token counting |
| [Prompting and Context](prompting_and_context.md) | System prompt, framing untrusted data, what fills the window |
| [Tools and Agents](tools_and_agents.md) | Tool-calling loops, agents, bounding them |
| [Subagent Architecture](subagent_architecture.md) | When to split vs. stay single-threaded, briefs, verification, routing, caching, security |
| [Model Context Protocol](model_context_protocol.md) | What MCP is, servers/clients, its security duties |
| [Retrieval and Embeddings](retrieval_and_embeddings.md) | RAG: chunk, embed, search, ground answers in data |
| [Evaluating Model Systems](evaluating_model_systems.md) | Success criteria, held-out sets, metrics, baselines |
| [Security of LLM Applications](security_of_llm_applications.md) | Prompt injection, untrusted output, least-privilege tools |
| [Cost, Latency and Caching](cost_latency_and_caching.md) | Tokens drive cost/latency; streaming, prompt caching, batching |
| [Running Models Locally](running_models_locally.md) | Open weights, quantization, llama.cpp/Ollama, the trade-offs |
| [Machine Learning Workflow Basics](machine_learning_workflow_basics.md) | Train/validation/test, overfitting, metrics, when not to train |
| [Pi Coding Agent Harness](pi_coding_agent.md) | `pi` config, Keychain `!command` auth, subscription boundaries, `-p` delegation, and multi-harness wiring |
| [How Agent Harnesses Handle Memory, Routing and Crashes](agent_harness_designs.md) | What hermes-agent, 9router, pi-durable and Flue do, and which ideas are worth borrowing |
| [Free Live Data for a Voice or Chat Assistant](free_live_data_for_assistants.md) | Keyless web search, exchange rates and weather, and what deserves a tool at all |
