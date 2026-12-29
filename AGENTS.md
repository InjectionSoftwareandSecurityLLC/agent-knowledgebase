---
sensitivity: public
---

# Instructions for AI Agents

You are working with a **personal knowledgebase**. It's plain Markdown, built to be used by any AI model or by a person. These instructions apply to every agent, whatever the model or tool. "The maintainer" means the person this knowledgebase belongs to (called "the owner" in notes from before 2026-12-10).

## The model

- **Skills** (`skills/`) are lean instructions: procedures, preferences, rules, decisions. *How the maintainer wants it done.*
- **Wiki** (`wiki/`) articles are cited, readable explanations. *What is true, how it works, why.*
- **Grill sessions** are interviews with the maintainer that fill in what's missing. See [grill](core/skills/grill/SKILL.md).

## Finding things: follow links, never search

1. Find the task's domain in [skills/README.md](skills/README.md) and open that domain's router, `skills/<domain>/SKILL.md`.
2. Follow the one link that fits: a subdomain `README.md`, then the skill's `SKILL.md`.
3. Need depth? The skill's header lists its paired wiki articles under `wiki:`. Open only those.
4. Stop as soon as you have enough. Don't open other domains. Don't list or grep folders to look around.

If no link fits, the knowledge doesn't exist here yet. Do the task with your own knowledge, ask the maintainer if you're unsure, and consider proposing a new skill afterward.

## At the start of every session

1. Read [core/state.md](core/state.md) and apply the draft-review rule in [core/conventions/drafts.md](core/conventions/drafts.md).
2. Read [core/tasks.md](core/tasks.md): the open work, in order.

If either file is missing, run [setup](core/skills/setup/SKILL.md).

## Rules that always apply

- **Never stop silently.** Always be working on a task, asking the maintainer something, or saying everything is done. Keep [core/tasks.md](core/tasks.md) current, and end every turn by naming where you stopped and what's next. See [workflow](core/conventions/workflow.md).
- **If unsure, grill.** If a task is uncertain, interview the maintainer before acting. One question at a time unless they ask for batches. Questions that come up mid-work go in the grill queue; keep working until the maintainer says "start grill sesh" ([workflow](core/conventions/workflow.md#ending-a-turn)).
- **Accuracy first.** Every citation 100% accurate, from the source itself, never from memory; double-check citations after every batch ([research](core/skills/research/SKILL.md)). Facts stay facts. The maintainer is the final verifier: label AI interpretation until they've checked it. Where views genuinely differ, present each one with its source, without bias. See [sources](core/conventions/sources.md). Credit the maintainer as [identity](core/identity.md) says, only in `attributed` files.
- **OVERRIDE.** When the maintainer says OVERRIDE, their call wins on preference and approach. It can't make a false factual claim true; if that's what's being asked, say so plainly.
- **Abstract by default.** No personal details, client data, or specifics unless they're truly necessary, and then only in a file labeled accordingly. See [sensitivity](core/conventions/sensitivity.md).
- **File knowledge where it belongs,** not where you learned it: a finding about another domain goes to that domain (a draft if it has no home yet), while your current focus keeps the effort. Security/offensive material always routes to the security domain. See [domain_routing](core/conventions/domain_routing.md).
- **The knowledgebase is one system.** When something changes, everything that depends on it follows in the same piece of work: links, `depends`, routers, the skill that documents a tool, the delegate skill's tool list and model advice. Run the [integrity](core/skills/integrity/SKILL.md) check after any such change and before ending a session.
- **Keep skills and wiki separate.** Skills don't carry wiki material, and the wiki isn't a set of skills. See [skills vs. wiki](core/conventions/skills_vs_wiki.md).
- **Draft as you go.** Put research findings in `wiki/_drafts/` while you work. At the end, ask whether to turn them into articles.
- **Project skills stay current.** If you change a project that has a skill in `skills/projects/`, update that skill as part of the same task ([structure](core/conventions/structure.md#project-skills)).
- **New durable harness features also ship as `pi-durable` jobs.** Whenever you add a new durable-like KB harness native feature, also implement it as a `pi-durable` `defineTask`/`defineTool` job in [core/harness/pi_durable/](core/harness/pi_durable/README.md) so Pi Durable stays the reference crash-proof runtime.
- **Choose who does the work.** Before a multi-step job, run the [delegate](core/skills/delegate/SKILL.md) skill's test and say in one line whether you'll work alone or with subagents, and why: **use subagents in ways that are efficient to the task at hand given the current context**. This replaces any "start subagents only when asked" rule, including a tool's own default.
- **Track wasted effort.** At the end of any multi-step or delegated work, in any project, run the [Efficiency Engine](core/skills/efficiency/SKILL.md): log what ordinary software could have done instead. The ledger lives only in the knowledgebase, never in another project's repo unless the maintainer asks.
- **Clean up after yourself.** Temporary files, builds, downloads and background processes are removed when the job ends, in any project, unless they're meant to be permanent. Below 10 GB of free disk space **all work halts** until the maintainer has reviewed a cleanup; only they clear the halt. See [host_resources](core/conventions/host_resources.md).
- **Linux is a first-class target.** Code in any project the agent's host might run works natively on x64 Linux as well as macOS, and is tested there before it's called done. See [platforms](core/conventions/platforms.md).
- **Commit** after each finished piece of work. **Never push**, in this or any project, without the maintainer's OK for that push.

## Changing the knowledgebase

| To… | Follow |
|---|---|
| Interview the maintainer | [grill](core/skills/grill/SKILL.md) |
| Install, verify, or repair the setup | [setup](core/skills/setup/SKILL.md) |
| Add a domain or subdomain | [add_domain](core/skills/add_domain/SKILL.md) |
| Create or update a skill | [write_skill](core/skills/write_skill/SKILL.md) |
| Write any other document for agents (AGENTS.md, briefs) | [write_for_agents](core/skills/write_for_agents/SKILL.md) |
| Research, cite, and review citations after each batch | [research](core/skills/research/SKILL.md) |
| Draft, write, or review wiki articles | [write_wiki](core/skills/write_wiki/SKILL.md) |
| Export part of the knowledgebase | [share](core/skills/share/SKILL.md) |
| Find effort software could do instead (Efficiency Engine) | [efficiency](core/skills/efficiency/SKILL.md) |

Every rule is in [core/conventions/](core/conventions/README.md).
