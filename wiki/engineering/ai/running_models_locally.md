---
title: Running Models Locally
summary: "When and how to run an open-weights model on your own hardware instead of calling an API — the privacy/cost/control trade-offs, what quantization and formats like GGUF buy you, the tools (llama.cpp, Ollama), and the honest limits versus a frontier API."
sensitivity: public
skills:
  - ../../../skills/engineering/ai/build_llm_feature/SKILL.md
external: []
last_verified: 2026-12-13
---

# Running Models Locally

> **In short:** You can run an open-weights model on your own machine or server instead of calling a hosted API. The reasons to: data never leaves your control, no per-token bill, and it works offline. The costs: the open models you can realistically run are weaker than the best hosted ones, you manage the hardware (RAM/VRAM is the binding constraint), and you own the ops. Tools like llama.cpp and Ollama make it a short path; *quantization* shrinks a model to fit your memory at some quality cost. Prototype against a hosted API; move local when privacy, cost at scale, or offline operation makes it worth the trade.

Not every model feature should call a cloud API. Running an open-weights model yourself is a real option with a clear set of trade-offs.

## Why local, and why not

**Reasons to run local:**
- **Privacy / data control.** The data never leaves your machine or network — decisive for sensitive data or strict compliance.
- **Cost at scale.** No per-token charge; once the hardware is paid for, inference is "free" in marginal terms. High, steady volume can beat API pricing.
- **Offline and latency-local.** Works with no network; no provider outage or rate limit.
- **Determinism and control.** The model doesn't change under you the way a hosted endpoint can.

**Reasons not to:**
- **Quality gap.** The best hosted frontier models are generally stronger than the open models you can run on modest hardware. For the hardest tasks, local may simply not be good enough — decide with [evals](evaluating_model_systems.md), not hope.
- **Hardware.** Memory (RAM, or GPU VRAM) is the binding constraint; a model that doesn't fit won't run well. Big models need serious GPUs.
- **Ops.** You now run and update an inference service, instead of a provider doing it.

## Quantization and formats

Model weights are large. **Quantization** stores them at lower precision (e.g. 8-bit or 4-bit instead of 16-bit), which cuts memory and speeds inference, at some loss of quality that is often small for moderate quantization. This is what lets a model fit on a laptop. The common packaging format in the local ecosystem is **GGUF**, used by the llama.cpp family;[^llama] models are distributed in several quantization levels so you pick the one that fits your memory.

## Tools

- **llama.cpp** is a widely used engine whose goal is "to enable LLM (and MLLM) inference with minimal setup and state-of-the-art performance on a wide range of hardware - locally and in the cloud",[^llama] built on the ggml library.[^llama] It runs GGUF models on CPU and GPU and ships a local HTTP server.
- **Ollama** and similar wrappers put a simple pull-and-run interface and a local API over the same idea — the quickest way to try a local model.
- Both expose an HTTP endpoint, often one that mimics a common API shape, so application code can target local or hosted with little change.

## Hardware limits: 16 GB class and Apple Silicon

Memory capacity and memory bandwidth bound what works well on a laptop:

- **Apple Silicon wired memory limit:** on macOS, unified memory is shared between CPU and GPU, and by default macOS caps GPU-wired memory at roughly two-thirds of total RAM (`iogpu.wired_limit_mb=0` uses the default). Raising the cap with `sudo sysctl iogpu.wired_limit_mb=<MB>` frees more headroom for larger models until the next reboot.
- **Model sizing on 16 GB machines:** 4-bit quantized dense models in the ~7B–12B range fit alongside a working KV cache; ~20B mixture-of-experts models sit near the ceiling and leave little room for long contexts (24 GB+ is more comfortable for those).
- **Agent workloads hit limits before chat does:** long system prompts plus multi-file context make prompt processing (prefill) slow even when token generation speed looks fine, and long autonomous runs fill the KV cache quickly. Sub-7B models also struggle more with structured tool calls, and tool-calling reliability depends on both the model weights and the serving runtime — test your actual harness and tool schemas rather than relying on general chat benchmarks.

## How to approach it

1. **Prototype against a hosted API** — fastest iteration, best quality baseline, and it tells you whether the task is even feasible.
2. **Write evals** so *is the local model good enough?* is a measured question, not a guess ([evaluating model systems](evaluating_model_systems.md)).
3. **Pick a model and a quantization that fit your memory**; measure quality against your evals and latency on your hardware.
4. **Move local when a reason above justifies it** — privacy, cost at volume, or offline — and keep the API as a fallback or for the hard cases a hybrid can route to.

The application patterns (prompting, tools, retrieval, security) are the same whether the model is local or hosted; only the endpoint and the quality/latency envelope change. For the build workflow, see [build an LLM feature](../../../skills/engineering/ai/build_llm_feature/SKILL.md).

**Defending it in operation:** [Exposed Self-Hosted Model Servers](../../defensive_security/ai_defense/self_hosted_model_exposure.md) (Defensive Security).

## Footnotes

[^llama]: ggml-org, *llama.cpp* (repository README: "LLM inference in C/C++"). https://github.com/ggml-org/llama.cpp (accessed 2026-12-11).
