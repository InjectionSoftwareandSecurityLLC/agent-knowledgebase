---
name: write_skill
description: >
  Create or update a skill in the knowledgebase: decide where it belongs,
  write it in the standard format, link it, and index it. Use when capturing
  how the maintainer wants something done, or when changing an existing skill.
sensitivity: public
wiki: []
external: []
---

# Write a Skill

**Use this when:** a procedure, preference, or decision rule should be remembered.

## Rules
- Pass the [skills vs. wiki test](../../conventions/skills_vs_wiki.md) first. Only *how the maintainer wants it done* goes in a skill.
- Follow the [skill format](../../conventions/skill_format.md). Aim for ~150 lines; never exceed 500.
- The `description` must say **what** and **when**. Write it last, once you know exactly what the skill covers.
- **Every step ends in something checkable,** and covers everything it should ("every changed file accounted for", not "review the changes").
- **Say what to do** rather than what to avoid. Keep a prohibition only for a hard limit, beside what to do instead.
- The full guide to wording and layout for agents is [write_for_agents](../write_for_agents/SKILL.md).
- **Cut lines that change nothing:** anything an agent would do anyway, or can see by looking in the project. Keep the unwritten convention and the reason it can't guess.
- A skill adapted from someone else's work is rewritten to this format and credited, with its licence, in [third_party](../../third_party/README.md). Never install an outside skill pack over the knowledgebase. Judge it by what the finished knowledgebase will need in any domain, not by what's used today (maintainer, 2026-12-10), and record what was left out and why.
- Label sensitivity honestly ([sensitivity](../../conventions/sensitivity.md)). Split out anything at a different level into its own file.

## Steps
1. Find its place by following the routers. Apply the [category rules](../../conventions/structure.md#creating-categories). A distinct topic gets its own subdomain immediately.
2. Create `<place>/<skill_name>/SKILL.md` from [the template](../../templates/skill.md).
3. Fill in Rules, Steps, and Decisions. Delete any section that's empty.
4. **Pairing:** if a wiki article covers the topic, add it under `wiki:` and add this skill under the article's `skills:`.
5. **Cross-domain links:** declare each one under `external:` with `by` and `summary` ([linking](../../conventions/linking.md)).
6. Add a row to the parent index or router.
7. Commit: `<domain>: add skill <name>` (or `update`).

## Updating an existing skill
- If the change needs depth (new options, new platforms), read the paired wiki article first and update the skill **from it**. Research only if the wiki doesn't cover it, and draft that research.
- Keep the description accurate after the change.

## Decisions
- If the skill is incomplete but worth keeping → put it in `skills/_drafts/` and don't index it ([drafts](../../conventions/drafts.md)).
- If you find yourself explaining *why* → move that text to a wiki draft.
- If unsure → grill the maintainer.
