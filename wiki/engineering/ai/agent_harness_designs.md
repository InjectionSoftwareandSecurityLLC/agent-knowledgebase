---
title: How Agent Harnesses Handle Memory, Routing and Crashes
summary: "What four open-source projects (hermes-agent, 9router, Pi with pi-durable, and Flue) do about an agent's memory, model choice, noisy tool output and interrupted work, and which ideas are worth borrowing."
sensitivity: public
skills:
  - ../../../core/skills/delegate/SKILL.md
external: []
last_verified: 2026-12-23
---

# How Agent Harnesses Handle Memory, Routing and Crashes

> **In short:** A harness is the program around a model that runs its tools and keeps its state. Four projects show four good ideas: memory with a hard size limit, named lists of models to fall back through, trimming noisy tool output before the model sees it, and saving every step so a crash costs nothing. Each idea can be copied without adopting the project.

A model call remembers nothing. Everything that makes an agent feel continuous (what it knows about you, which model answers, what happens when the process dies) is the harness's job. These projects each take one of those problems seriously.

| Project | What it is | Licence | Strongest idea |
|---|---|---|---|
| hermes-agent (Nous Research) | A "self-improving AI agent" with a terminal UI and a gateway to chat apps[^hermes] | MIT[^hermes] | Bounded memory and staged learning |
| 9router | A local gateway that puts many model providers behind one address[^router-arch] | MIT[^router] | Named fallback lists |
| Pi and pi-durable (Earendil Works) | "[A] minimal, extensible agent harness", with an experimental runtime that survives crashes[^pi][^durable] | MIT[^pi] | Durable turns |
| Flue | A TypeScript framework where an agent is a function[^flue-build] | Not checked | Durable steps inside a tool |

## Memory that can't grow forever

hermes-agent keeps two small files: `MEMORY.md`, capped at 2,200 characters, and `USER.md`, capped at 1,375. Both are placed in the system prompt when a session starts and stay frozen until the next one, which keeps the provider's prompt cache valid. When a write would go over the limit, the memory tool returns an error, so the agent has to merge or drop something itself rather than lose entries silently.[^h-memory]

After a turn, a background review can save memories or improve skills. It can run on a cheaper model, with a cap on the input tokens it may use.[^h-memory]

Skills follow the same restraint. The agent sees a short list first and opens a full skill only when needed. The documentation asks that a skill capture "lessons, not logs": a general rule and its reason, without the story of the incident. An optional setting, `write_approval`, holds the agent's own edits until a person approves them. It is off by default.[^h-skills]

## Choosing a model, and what to do when it refuses

9router's central idea is the *combo*: a named, ordered list of models, tried in turn.[^router] Within one provider it can also move between several accounts, resting an account that has just failed.[^router-arch] Its dashboard shows countdowns to each quota reset and what the usage would have cost at list price, which it says plainly is an estimate and not a bill.[^router]

Two cautions before running it:

- **The defaults are open.** The first login password is `123456` unless you set one, and the API doesn't require a key.[^router] Change both before it listens on anything but your own machine.
- **It imitates another client.** For OpenCode's free tier, it rewrites tool definitions to match a captured copy of the OpenCode command-line tool.[^router-arch] Presenting one program as another may break a provider's terms, so read them first.

## Trimming before summarising

Long sessions fill the context window, mostly with old tool output. hermes-agent starts compressing at half the window by default. Its first pass makes no model call: it replaces old tool results with a placeholder. Only then does a model summarise the middle of the conversation. If summaries keep failing, it waits longer between tries (60, 300, then 900 seconds) and falls back to a summary built without a model.[^h-compress]

9router works earlier, compressing tool results on their way to the model. Its README claims savings of 20–40% of tokens,[^router] a figure this page hasn't tested.

## Surviving a crash

pi-durable commits conversations, model turns and tool calls to storage "before anything is shown". If the process dies partway, reopening the storage carries on from there. The details show what durability really takes:[^durable]

- **Tools must say whether they can safely run twice.** One marked `replay: "safe"` is rerun after a crash. For any other, the model is told the call was interrupted.
- **Requests carry an ID,** so sending the same one again finds the first instead of repeating it.
- **A crash loop has a limit:** work that keeps killing its process is eventually stopped.
- **A tool can wait without a running process,** for a person or a webhook, and be woken later.

Its README opens with a warning: "The API changes without notice between releases."[^durable] Pi itself has no built-in permission system and runs with your own user's access, so its authors suggest a container or sandbox where that matters.[^pi]

Flue brings the same idea down to a single tool. A durable tool wraps each side effect in `step.do(name, fn)`. The result is recorded, and a rerun returns the record instead of repeating the work. A crash between doing and recording still repeats that step, so each one must be safe to run twice.[^flue-api]

## Borrow or adopt?

*This section is judgement, not reporting.* Adopting any of these means taking on its release pace, its security defaults and its view of how an agent should work. The ideas are small enough to copy. The harness that ships with this knowledge base took that route in December 2026: it has named model chains, a filter that shortens noisy command output and keeps the original, a journal of durable steps, a queue where proposed changes wait for approval, and costs shown at list price. They're described in its [README](../../../core/harness/README.md).

## Further reading

- [Subagent Architecture](subagent_architecture.md): when to split work between agents at all.
- [Pi Coding Agent Harness](pi_coding_agent.md): setting up and using Pi.
- [Cost, Latency and Caching](cost_latency_and_caching.md): why a frozen prompt saves money.

## References

[^hermes]: Nous Research, *hermes-agent* (README), GitHub. https://github.com/nousresearch/hermes-agent (accessed 2026-12-23).
[^h-memory]: Nous Research, *Memory*, Hermes Agent documentation. https://hermesagent.com/docs/user-guide/features/memory (accessed 2026-12-23).
[^h-skills]: Nous Research, *Skills*, Hermes Agent documentation. https://hermesagent.com/docs/user-guide/features/skills (accessed 2026-12-23).
[^h-compress]: Nous Research, *Context compression and caching*, Hermes Agent documentation. https://hermesagent.com/docs/developer-guide/context-compression-and-caching (accessed 2026-12-23).
[^router]: decolua, *9router* (README), GitHub. https://raw.githubusercontent.com/decolua/9router/master/README.md (accessed 2026-12-23).
[^router-arch]: decolua, *Architecture*, 9router, GitHub. https://raw.githubusercontent.com/decolua/9router/master/docs/ARCHITECTURE.md (accessed 2026-12-23).
[^pi]: Earendil Works, *Pi* (README), GitHub. https://raw.githubusercontent.com/earendil-works/pi/main/README.md (accessed 2026-12-23).
[^durable]: Earendil Works, *pi-durable* (README), GitHub. https://raw.githubusercontent.com/earendil-works/pi/main/packages/durable/README.md (accessed 2026-12-23).
[^flue-build]: Flue, *Building agents*. https://flueframework.com/docs/guide/building-agents/ (accessed 2026-12-23).
[^flue-api]: Flue, *Agent API*. https://flueframework.com/docs/reference/agent-api/ (accessed 2026-12-23).
