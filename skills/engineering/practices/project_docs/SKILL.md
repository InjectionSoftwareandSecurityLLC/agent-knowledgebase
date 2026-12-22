---
name: project_docs
description: >
  Write or repair the documentation for a tool or library: what each page is
  for, the order to teach things in, and checks that keep it true. Use when a
  project needs a README, guide or docs site, or its docs have drifted.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/practices/technical_writing_for_software.md
external: []
---

# Project Documentation

**Use this when:** other people, or the maintainer in a year, need to use the project.

## Rules
- **Four kinds of page, kept apart:**

| Page | Job |
|---|---|
| Quick start | From install to the first working result. Teaches nothing |
| Learn | The ideas in order, each introduced by the problem it solves |
| Guide | One task, titled the way someone would search for it |
| Reference | One exact entry for each command, option or public function |

- **Each fact has one home.** Everywhere else links to it.
- **Never lean on an idea the reader hasn't met.** Order the ideas by what each one needs first.
- **Every example runs,** and shows one thing. Test the examples, or include them from tested files.
- Guides come from questions people really ask. Going through the interface item by item makes reference, not guides.
- Short factual sentences, one term per idea ([shared_language](../shared_language/SKILL.md)). Any selling stays in the opening.
- **The opening says what the thing is, who uses it and where it comes from.** Leave out how it's built and assurances nobody asked for, and any AI wording ([workflow](../../../../core/conventions/workflow.md)).

## Steps
1. List what the project offers (commands, options, public functions) and who uses it. A small tool may need one README with these four parts.
2. Compare with the docs: missing entries, entries for things that are gone, facts stated twice, examples that fail.
3. Write the quick start first and follow it on a clean setup.
4. Add checks the project can run: links resolve, examples work, every command or option has an entry. Keep old addresses working when pages move.
5. Read it through as a newcomer and fix the first place you get lost.

## Decisions
- If the docs and the code disagree → find out which is right before changing either.
- If it's an offensive security tool → state the authorized use and the lab setup at the start.
- If unsure → grill the maintainer.
