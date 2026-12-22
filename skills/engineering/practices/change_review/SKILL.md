---
name: change_review
description: >
  Review a diff on two separate questions: does it follow the project's
  standards, and does it do what was asked? Use when reviewing a branch, a
  pull request or uncommitted work.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/practices/code_review.md
external: []
---

# Change Review

**Use this when:** checking a change before it lands. It sits beside a tool's own bug-finding review, which covers correctness.

## Rules
- **Keep the two answers apart.** A change can follow every standard and build the wrong thing, or the reverse. Report each under its own heading, without merging or ranking across them.
- The project's documented standards win over the smell list. Skip anything a linter already enforces.
- A breach of a written standard is a finding. A smell is a judgement call, and is labelled as one.

## Steps
1. Fix the starting point (commit, branch or tag), and check that it resolves and the diff isn't empty. Include untracked files.
2. **Standards:** read the project's written conventions (and its project skill (not included in this export), if it has one), then go through the diff. Cite the rule for each breach.
3. **Smells:** go through the [list of twelve](smells.md), naming the smell and quoting the code.
4. **Request:** find what was asked for (the issue, spec, grill notes or conversation). Report what's missing or partial, what was added without being asked, and what looks done but wrong. Quote the line of the request each time.
5. End with the number of findings under each heading and the worst one in each.

## Decisions
- If it's your own work → fix the clear faults and say what they were; bring the maintainer only the judgement calls (maintainer, 2026-12-11).
- If it's someone else's code → report, and change nothing.
- If it's going to be a pull request, or a merge has conflicts → [pull_requests](../pull_requests/SKILL.md).
- If nothing records what was asked → say so and review standards only.
- If the same mechanical mistake keeps appearing → propose a lint rule or check instead of another written rule.
- If unsure → grill the maintainer.
