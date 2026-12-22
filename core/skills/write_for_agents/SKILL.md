---
name: write_for_agents
description: >
  Write or repair any document an agent works from: a project's AGENTS.md or
  CLAUDE.md, a skill, a brief, a standards file. Use when setting up a
  project for agents, when an agent ignores or misreads instructions, or when
  an instruction file has grown too long.
sensitivity: public
wiki: []
external: []
---

# Write for Agents

**Use this when:** an agent will act on the text. For the knowledgebase's own skills, [write_skill](../write_skill/SKILL.md) adds our format and filing rules. The aim is that an agent works the **same way** each time, even when the results differ.

## Rules: what goes where
- **Always-loaded text costs on every turn.** Keep `AGENTS.md`, `CLAUDE.md` and skill descriptions to what nearly every task needs, plus pointers to the rest.
- **Place each thing by how soon it's needed:** a step in the file; reference in the file; or a separate file behind a pointer. What every path needs stays in. What only some paths need moves out.
- **A pointer says what's there and when to open it.** Its wording decides whether an agent ever does: "Before adding a package, read X" works, "see also X" doesn't. If a needed file keeps being missed, sharpen the pointer first, and copy the content in only if that fails.
- **Keep an idea together:** its definition, rules and exceptions under one heading.
- **Each fact has one home.** The project itself counts as one: don't copy what a config file, a script list or `--help` already says. Write down what can't be found by looking: the unwritten convention, the reason, the trap.

## Rules: how to write it
- **End every step on something checkable, covering everything it should.** "Every changed file accounted for" gets thorough work. "Review the changes" gets a glance.
- **If a step keeps being rushed,** sharpen its finish line first. If that fails, hide the later steps by giving this one to a separate session or agent.
- **Use one strong, familiar word for a key idea and repeat it.** "Get a *red* test" carries more than a sentence of explanation. An invented word has to be defined, so prefer one that exists.
- **Say what to do.** Naming a forbidden thing puts it in mind. Keep a ban for a hard limit, with the right action beside it.
- **Cut lines that change nothing.** Would the agent do this anyway? If so, delete the whole sentence. If two people disagree, run it with and without.
- **If a machine can check it, make it a check** ([guardrails](../../../skills/engineering/practices/guardrails/SKILL.md)), not a line of text.

## Steps: an instruction file for a project
1. List what an agent gets wrong or has to hunt for there. Those are the only candidates.
2. Sort them: a check, a line in the always-loaded file, a separate file with a pointer, or nothing.
3. Write the always-loaded file: what the project is in a line, the commands that matter if they aren't obvious, the traps, the pointers. Where a tool insists on its own file name, have that file import one shared `AGENTS.md`.
4. Put coding standards in their own file, read when reviewing. The agent that writes the code already has the most to hold.
5. Test it: give a fresh agent a typical task and watch what it opens, skips and gets wrong. Fix those lines.

## Steps: repairing one that's grown
1. Mark each line: still true? bears on the job? said elsewhere? changes anything?
2. Delete what fails, and move what only some tasks need behind a pointer.
3. Look for the same idea spelled out in several places, and settle on one word for it.

## Decisions
- If one document serves two different jobs → split it by job.
- If people must remember to use it (it never loads by itself) → keep few of those, and list them in one index.
- If unsure → grill the maintainer.
