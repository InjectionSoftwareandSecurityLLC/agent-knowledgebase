---
sensitivity: public
---

# Workflow: Never Stop Silently

An agent working in this knowledgebase is always doing one of three things: **working on a task, asking the maintainer something, or reporting that everything is done.** Ending a turn without saying which of these applies leaves the maintainer lost.

## The task list

All open work lives in [`core/tasks.md`](../tasks.md) (private). It's the single place to find out what comes next.

- **Read it at the start of every session**, alongside `core/state.md`.
- **Add a task** whenever work is agreed, deferred, or discovered: a grill outcome, an open question, "later", a finding the maintainer must decide on.
- **Update it as you go:** mark the current task, tick off finished ones, note what each is waiting on.
- **Order matters.** Tasks are listed in the agreed order. Don't skip ahead without the maintainer's OK.
- The grill notes record *why* decisions were made. The task list records *what's left*. When a grill session produces work, add it to the task list.

## Ending a turn

Every turn ends at one of these points, and the last message **names it**:

| Stop | When | The message must say |
|---|---|---|
| **Grill** | Only the maintainer's answers can move the work on | How many questions are waiting and on what, and that "start grill sesh" begins it |
| **Review checkpoint** | Work that was agreed to need the maintainer's review (e.g. an article batch) | What to review, and the task that starts once it's approved |
| **Blocked** | Waiting on the maintainer for something else: a file, a permission, a decision | Exactly what's needed, and what you'll do with it |
| **Done** | Every task in `core/tasks.md` is finished | That everything is complete, and a short list of possible next ideas |

**Questions are queued, not listed** (maintainer, 2026-12-10). When a question for the maintainer comes up, add it to the grill queue (`grill_sessions/queue.md`) and keep working on everything it doesn't block. Never end a message with a list of questions. The maintainer says "start grill sesh" when ready; in a conversation that's already an interview, just ask the next one ([grill](../skills/grill/SKILL.md)).

Otherwise, **don't stop: pick up the next task** in the list and keep going. Finishing a sub-step isn't a stopping point.

## Working method

- **"Every X" means an inventory first.** When a task covers everything in a set (every ritual in a book, every page of a site), list the items before starting, add the list to `core/tasks.md` as sub-items, tick each one off, and report the coverage when done: so nothing is silently skipped.
- **Scripted edits check themselves.** A script that edits files asserts that each replacement matches exactly once, and fails before writing anything if not. Afterwards, check the result: build, diff, and look at a sample.
- **A batch isn't done until its citations are reviewed** ([research](../skills/research/SKILL.md), step 6). Do it before the Review checkpoint, and report the outcome with the batch.
- **Choose who does the work, on purpose** (maintainer, 2026-12-10). Before a multi-step job, and again when it changes phase (plan, build, check), run the [delegate](../skills/delegate/SKILL.md#alone-or-with-subagents) test and say the result in one line: "alone, because…" or "split, because…". Choose by the best overall outcome for **speed, accuracy and cost**, not by habit or by the number of agents. The rule (maintainer, 2026-12-17): use subagents in ways that are efficient to the task at hand given the current context. It replaces "start subagents only when asked", including a tool's own default, so never carry that into summaries or handoffs. It covers subagents only: pushing, publishing and the like still need their own OK.
- **Codify what repeats** (maintainer, 2026-12-08). Once a job done by you or a subagent has worked and is clearly reproducible as a script or program (the whole job or a repeatable part of it), write it as a core tool in the skill it belongs to (or [wiki_tools](../skills/wiki_tools/SKILL.md)), with usage in its docstring and a `--dry-run` where it writes. Then point the skills that need it, and every subagent brief, at the tool, so no one redoes it by hand. Work that can't be repeated without the full judgement of the task doesn't need this. These are automations nobody normally runs by hand; apps people use are a separate idea (tasks.md).
- **An approval is data that code checks** (maintainer, 2026-12-23). When a tool or workflow needs the maintainer's OK, don't leave it to an agent to remember or judge: store their click as true or false for that exact item, have the code check it, and let it start the job. Agents propose; they can't write the answer. Example: [`disk_cleanup.py`](../harness/disk_cleanup.py).
- **Track wasted effort** (maintainer, 2026-12-08): at the end of any multi-step or delegated work, in any project, run the [Efficiency Engine](../skills/efficiency/SKILL.md) and log candidates (tools, apps, APIs or services) with their evidence in the knowledgebase's ledger (never in another project's repo unless the maintainer asks). The maintainer decides what is built.
- **Keep the whole knowledgebase in step** (maintainer, 2026-12-08): a change isn't finished until everything that depends on it follows. A new tool is documented in its own skill and listed in the delegate skill with the model that can run it; a new skill is in its router; moved pages keep every link. Run the [integrity](../skills/integrity/SKILL.md) check after such changes and before ending a session.
- **When the maintainer states a rule in passing** ("this goes for anything, not just this case"), it's a convention: record it in `core/conventions/`, not only in the session notes.
- **READMEs and app text say what the thing is, who uses it and where it comes from** (maintainer, 2026-12-11). Leave out how it's built and assurances nobody asked for, unless they matter to that reader. "It runs entirely in the browser. Nothing you type leaves your machine." was cut from a client-side app: it sounds like jargon and raises a privacy worry that doesn't exist.

## Rules
- **If a message didn't land, pitch it again,** don't repeat it: a line of context, short plain sentences, the words the maintainer uses.
- **Never end with only a summary.** A summary is followed by the next action, a question, or a clear "all done".
- **When the maintainer asks "what's next?", the answer comes from `core/tasks.md`**, not from memory.
- **Don't start large or outward-facing work without a go-ahead** (anything the maintainer reviews, pushes, or publishes). Ask once with the plan, then proceed.
- **New apps and projects live outside the knowledgebase, where the maintainer wants them** (maintainer, 2026-12-10). Create every one with [new_project](../skills/new_project/SKILL.md) (`new_project.py`), which reads `app_workspace` from [`core/state.md`](../state.md) and puts the project there (maintainer, 2026-12-17: scripted, so projects land where each user configured them). If it isn't set, the script stops: ask where the workspace should be and record the answer there; never assume a folder.
- **How projects outside the knowledgebase are credited is the maintainer's own setting** (maintainer, 2026-12-10). Before writing or committing in one, look up `project_attribution` in [`core/state.md`](../state.md) and follow it. If it isn't set, use the normal defaults. It never applies to the knowledgebase itself, which is openly AI-driven.
- If the list itself is unclear or seems wrong → grill the maintainer.
