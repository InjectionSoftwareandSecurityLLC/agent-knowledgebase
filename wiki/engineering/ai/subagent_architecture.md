---
title: Subagent Architecture
summary: "When splitting work across subagents pays off versus staying single-threaded, how to write briefs and isolate context, orchestration and verification patterns, model routing and caching, and security boundaries."
sensitivity: public
skills:
  - ../../../core/skills/delegate/SKILL.md
external: []
last_verified: 2026-12-13
---

# Subagent Architecture

> **In short:** Subagents isolate noisy search or parallel independent work in fresh context windows and return condensed summaries, at a steep token multiplier. Split only when slices are genuinely independent or read-only; keep tightly coupled edits in one thread, give every subagent explicit boundaries and output formats, verify results through programmatic gates rather than trusting reports, and never combine private data, untrusted content, and external communication in one agent.

A single agent running in a tool loop eventually hits context limits, accumulates irrelevant tool output, or works sequentially through independent slices. Delegating work to subagents can overcome those limits, but every extra agent multiplies token usage and introduces coordination failures.[^multi][^eff]

## When splitting pays off — and when it costs more

Anthropic's multi-agent research evaluation found that a lead-and-subagent system (Claude Opus 4 coordinating Claude Sonnet 4 subagents) "outperformed single-agent Claude Opus 4 by 90.2% on our internal research eval", and that "token usage by itself explains 80% of the variance", alongside tool-call count and model choice.[^multi] The cost is substantial: in Anthropic's measurements, "agents typically use about 4× more tokens than chat interactions, and multi-agent systems use about 15× more tokens than chats."[^multi]

Because of that multiplier, splitting only pays off when the task's structure fits independent contexts:

| Fits subagents | Fits a single agent |
|---|---|
| Broad parallel search or research across disjoint sources[^multi] | Tightly coupled code changes sharing mutable interfaces[^multi][^cog] |
| Work that exceeds one context window when split cleanly[^multi][^ctx] | Iterative back-and-forth with a user where conversation is the context |
| Isolating verbose read-only work (log mining, code search) so only a summary returns[^sub][^ctx] | Small tasks where coordination overhead outweighs parallelism[^eff] |

Anthropic's general engineering guidance applies with extra force here: "finding the simplest solution possible, and only increasing complexity when needed."[^eff]

## Designing subagent briefs and context

A subagent starts in a fresh context window without the parent conversation's full history.[^sub] Everything it needs to stay on scope has to arrive in its brief or in files it is directed to read:

- **Explicit task contract.** Anthropic's multi-agent post summarizes what prevents duplicated or wandering work: "Each subagent needs an objective, an output format, guidance on the tools and sources to use, and clear task boundaries."[^multi]
- **Condensed returns.** Context-engineering guidance recommends isolating heavy exploration in a subagent that "returns only a condensed, distilled summary of its work (often 1,000-2,000 tokens)."[^ctx] Keeping bulky search traces out of the coordinator's window slows context growth across turns.[^sub][^ctx]
- **Just-in-time loading and external state.** Rather than pasting large corpora up front, pass lightweight references (file paths or queries) so subagents read on demand, and let agents write durable notes or artifacts outside the conversation window so state survives compaction or interruptions.[^ctx]
- **Effort scaling.** Models struggle to judge how many workers or tool calls a task warrants; embedding explicit effort-scaling rules in the prompt (for example, one agent for simple lookups, several only for broad comparisons) prevents over-spawning.[^multi]

## Orchestration and verification patterns

Anthropic's workflow taxonomy groups common multi-call designs into five patterns: *prompt chaining* (sequential steps with programmatic checks between them), *routing* (sending inputs to specialized handlers), *parallelization* (independent sections or voting), *orchestrator-workers* (a lead dynamically breaking down work for workers), and *evaluator-optimizer* (one call generating while another evaluates against a rubric).[^eff]

Two operational patterns matter most once subagents start writing files or reports:

- **Dedicated verification.** In Anthropic's research system, a lead agent finishes the search loop and hands its findings to a separate `CitationAgent`, which "processes the documents and research report to identify specific locations for citations."[^multi] Pairing worker subagents with deterministic checks (schemas, compilers, link checkers) or a fresh read-only verifier prevents a builder from repeating its own misreadings.
- **Filesystem isolation and checkpoints.** Coding harnesses can isolate editing subagents in temporary git worktrees so parallel writes do not clobber shared working files.[^sub] For long runs, Anthropic recommends "safeguards like retry logic and regular checkpoints" so rate limits or tool failures resume cleanly instead of restarting from scratch.[^multi]

## Model routing and cost control

Multi-agent systems spend most of their budget re-reading growing conversation prefixes across turns, not generating final tokens. Four levers control that bill:

- **Route by judgement, not habit.** Use smaller, cheaper models for mechanical, read-heavy, or tool-backed jobs, and reserve frontier models for orchestration, ambiguous judgement, or complex synthesis.[^eff][^sub]
- **Prefix caching.** Prompt caching discounts repeated prefixes sharply — Anthropic documents cache reads at 0.1× base input price on standard models (and 0.05× on newer tiers), with 5-minute or 1-hour TTLs.[^cache] Keeping the stable part of a shared brief identical and placing slice-specific instructions last maximizes prefix reuse across turns and workers.
- **Bounded thinking and output.** Lowering reasoning effort on routine steps and returning short summaries rather than raw logs trims both latency and parent-context growth.[^costs][^ctx]
- **Evaluate end states.** Because agents take non-deterministic paths across runs, judge stateful agents by their end state against a rubric and keep human spot checks alongside automated evaluation.[^multi]

## Failure modes and security boundaries

- **Conflicting implicit assumptions.** Parallel writers working on coupled code or shared files silently make incompatible design choices that fail to merge cleanly.[^multi][^cog]
- **Over-spawning and wandering.** Without explicit stopping rules and call budgets, agents spawn too many subagents for trivial lookups or keep searching after enough evidence is gathered.[^multi]
- **Usage-limit interruptions.** Parallel workers draw from the same rate or spend pool; harnesses such as Claude Code provide settings like `autoContinueAtUsageLimit` to manage waiting out limits, while idempotent scripts and on-disk plans make resuming safe.[^costs][^multi]
- **Prompt injection and the lethal trifecta.** Simon Willison defines the *lethal trifecta* of agent capabilities as "Access to your private data", "Exposure to untrusted content", and the ability to communicate externally — warning that combining all three enables data exfiltration and that "Guardrails won’t protect you" reliably.[^trifecta] For any subagent that fetches untrusted web pages or external documents, strip access to private files and remove external write/send tools, and treat subagent reports as untrusted data rather than executable instructions. See [Security of LLM Applications](security_of_llm_applications.md).

## Perspectives

Engineers disagree on how broadly multi-agent architectures should be applied to software work:

- **Parallel orchestrator-workers for wide, decomposable tasks (Anthropic).** Anthropic reports large accuracy gains (90.2%) from parallel subagents on open-ended research tasks where exploration splits into independent paths, while explicitly noting that "most coding tasks involve fewer truly parallelizable tasks than research, and LLM agents are not yet great at coordinating and delegating to other agents in real time."[^multi]
- **Single-threaded agents by default (Cognition).** Walden Yan (Cognition) argues against multi-agent coding architectures on two context-engineering principles — *share context* and "Actions carry implicit decisions, and conflicting decisions carry bad results" — recommending a single-threaded linear agent (with context compression when needed) rather than parallel subagents that cannot see one another's intermediate decisions.[^cog]

Both positions converge on the same practical boundary: parallel subagents excel at read-only exploration and genuinely disjoint slices, whereas tightly coupled implementation belongs in a single shared context.

## Further reading

- Anthropic, [*How we built our multi-agent research system*](https://www.anthropic.com/engineering/multi-agent-research-system): concrete token-multiplier data, brief design, and `CitationAgent` verification.[^multi]
- Walden Yan, [*Don't Build Multi-Agents*](https://cognition.com/blog/dont-build-multi-agents): the case for single-threaded context continuity on coupled tasks.[^cog]
- [Tools and Agents](tools_and_agents.md): single-agent tool loops, error handling, and loop limits.
- [Cost, Latency and Caching](cost_latency_and_caching.md): prompt caching mechanics and token-cost drivers.

## References

[^multi]: Jeremy Hadfield, Barry Zhang, Kenneth Lien, Florian Scholz, Jeremy Fox, and Daniel Ford, *How we built our multi-agent research system*, Anthropic Engineering, 2025-06-13. https://www.anthropic.com/engineering/multi-agent-research-system (accessed 2026-12-13).
[^eff]: Erik Schluntz and Barry Zhang, *Building effective agents*, Anthropic Engineering, 2024-12-19. https://www.anthropic.com/engineering/building-effective-agents (accessed 2026-12-13).
[^sub]: Anthropic, *Create custom subagents*, Claude Code Documentation. https://code.claude.com/docs/en/sub-agents (accessed 2026-12-13).
[^cog]: Walden Yan, *Don't Build Multi-Agents*, Cognition, 2025-06-12. https://cognition.com/blog/dont-build-multi-agents (accessed 2026-12-13).
[^ctx]: Prithvi Rajasekaran, Ethan Dixon, Carly Ryan, and Jeremy Hadfield, *Effective context engineering for AI agents*, Anthropic Engineering, 2025-09-29. https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents (accessed 2026-12-13).
[^trifecta]: Simon Willison, *The lethal trifecta for AI agents: private data, untrusted content, and external communication*, simonwillison.net, 2025-06-16. https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/ (accessed 2026-12-13).
[^costs]: Anthropic, *Manage costs effectively*, Claude Code Documentation. https://code.claude.com/docs/en/costs (accessed 2026-12-13).
[^cache]: Anthropic, *Prompt caching*, Claude Platform Documentation. https://platform.claude.com/docs/en/build-with-claude/prompt-caching (accessed 2026-12-13).
