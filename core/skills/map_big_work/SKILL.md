---
name: map_big_work
description: >
  Find the way through a project too big and unclear to plan in one go, by
  keeping a map of the decisions still to make and settling them one at a time.
  Use for an album, a book, a campaign, a new product or any effort where the
  steps aren't visible yet.
sensitivity: public
wiki: []
external: []
---

# Map Big Work

**Use this when:** the destination is roughly known but the route isn't, and it won't fit in one session. If every question can be settled in one conversation, use [grill](../grill/SKILL.md). If the decisions are made and only the work is left, plan it ([spec_and_slices](../../../skills/engineering/practices/spec_and_slices/SKILL.md) for code).

## Rules
- **Name the destination first.** It fixes what's in scope. One or two lines.
- **The map holds decisions, not work.** Wanting to start building usually means that part of the map is finished.
- **Open question or fog?** If you can state the question exactly, list it, even if it can't be answered yet. If you can't, leave it as a loose line under *Not clear yet*. Don't cut fog into neat pieces.
- **Say what blocks each question.** Any unblocked one can be taken next.
- **Each answer is kept in one place.** The map gives the gist and links to it.
- **Only the maintainer settles the maintainer's questions.** Agents settle the ones facts can answer.

## The map
A task in `core/tasks.md` that links to one file. For the knowledgebase's own work the file sits in `grill_sessions/`; for a project, wherever that project keeps plans.

| Section | Holds |
|---|---|
| Destination | What done looks like |
| Decided | One line per answer, with a link to the detail |
| Open questions | The question, its kind, what blocks it |
| Not clear yet | Loose suspicions |
| Out of scope | What was ruled out, and why |

Kinds: **look up** (research by an agent), **try it** (a sketch, demo or prototype the maintainer reacts to), **ask** (grill the maintainer), **ask someone else** ([ask_someone](../ask_someone/SKILL.md)), **do first** (a chore that must happen before a decision can be made).

## Steps
1. Grill for the destination, then broadly across the whole effort rather than deep into one part. Stop if there's no fog: no map is needed.
2. Write the map. Start the *look up* questions at once, as they need nobody.
3. Each session, take **one** unblocked question, settle it and record it. Then update the map: add new questions, sharpen fog that has cleared, and rule out what falls past the destination.
4. When nothing is left open or unclear, hand over: turn the decisions into a plan of work.

## Decisions
- If an answer undoes an earlier one → change the map and say so.
- If unsure → grill the maintainer.
