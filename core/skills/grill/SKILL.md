---
name: grill
description: >
  Run a grill session: interview the maintainer, one question at a time, until there
  is enough information to act with confidence. Use before any uncertain task,
  when starting a new domain, or whenever the maintainer asks to be grilled.
sensitivity: public
wiki: []
external: []
---

# Grill Session

**Use this when:** you'd otherwise have to guess at something that matters.

## Rules
- **One question at a time** by default. If the maintainer asks for batches ("give me 5 at a time"), do that until they say otherwise.
- **The maintainer starts the session** (maintainer, 2026-12-10). Questions that come up during other work go into the queue (`grill_sessions/queue.md`), not into a message as a list. Keep working on what they don't block, and end the turn by saying how many are waiting and that "start grill sesh" begins it. Start one unprompted only when the conversation is already an interview, or when nothing can continue without the answer.
- Use what you already know to ask **sharp, specific** questions. **Facts are your job, decisions are the maintainer's:** look up anything that can be looked up before asking.
- Each question gives just enough context to answer it. When there are real options, list them and **give a recommendation** with a short reason, worded so that "yes" accepts it.
- **Compare the items in a set before asking about it** (maintainer, 2026-12-10). When the scope is "all of these" (templates, variants, features), lay them side by side first and say in the first question which are the same thing, what exactly differs, and which would be duplicate work. Separate entries in the wiki, one per tradition, don't mean separate things to build. Learned on the sigil app: two of its four "templates" were identical petal for petal and a third was the same Rose in Hebrew, and nobody was told until all four were built.
- **Ask in order of dependence.** If a question hangs on another answer, hold it until that answer is in, then rework what's left.
- **If a question is about a picture, show the picture,** with the parts in question circled and numbered, so the maintainer can answer by number (maintainer, 2026-12-10). This holds in every task, not only figure work: a question dialog can't show images, so open a labelled contact sheet on the maintainer's screen first (`open <file>` on macOS), one sheet per question, and never ask them to identify photos from a description (maintainer, 2026-12-11, sorting band photos).
- **Point out contradictions** with earlier answers, existing files, or established fact. A contradiction can mean the old information needs updating, or that two valid views coexist. Neither is a problem. Only conflicts that would cause inaccuracy or breakage must be resolved.
- **OVERRIDE**: when the maintainer says it, their decision stands. It still can't make a false factual claim true; say so if that's what's being asked.
- **Abstract** what you record. Keep personal specifics only where they're genuinely necessary ([sensitivity](../../conventions/sensitivity.md)).
- Write nothing to skills or the wiki until the maintainer confirms your summary.
- **Read each answer for what it actually says.** The maintainer often picks an option and adds changes ("B, but…"). Apply the changes, not just the letter. If an answer states a general rule ("this goes for anything"), record it as a convention ([workflow](../../conventions/workflow.md#working-method)).

## Steps
1. Collect the questions waiting in the queue (`grill_sessions/queue.md`), and drop any that earlier answers or a lookup have settled. Create `grill_sessions/YYYY_MM_DD_topic.md` from [the template](../../templates/grill_session.md). It's always `private`.
2. State the topic and what the session should settle, in one or two lines.
3. Ask questions in order of importance, foundational ones first. **After each answer, record it in the notes file** in short form before asking the next question, so nothing is lost if the session is interrupted.
4. When you're confident, say so. Then **summarize** every decision, plus any defaults you're adding that the maintainer didn't state, and ask for confirmation.
5. Apply the corrections. Record the outcome in the notes file, and remove the answered questions from the queue.
6. Build what was decided ([write_skill](../write_skill/SKILL.md), [write_wiki](../write_wiki/SKILL.md), [add_domain](../add_domain/SKILL.md)), then commit.

## Decisions
- If the maintainer seems overwhelmed or the answers get short → ask fewer, simpler questions and offer a sensible default.
- If an answer opens a large new topic → note it as a candidate for its own session rather than going down that path now.
- If notes from an earlier session already answer a question → don't ask it again. Cite the earlier answer and ask only whether it still holds.
- If unsure whether you know enough → you don't. Ask one more question.
