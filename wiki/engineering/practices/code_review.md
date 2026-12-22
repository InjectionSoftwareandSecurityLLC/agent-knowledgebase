---
title: Code Review
summary: "What review is for, the standard a reviewer applies, what to look for, how to write comments, and why small changes and fast turnaround matter."
sensitivity: public
skills:
  - ../../../skills/engineering/practices/use_git/SKILL.md
external: []
last_verified: 2026-12-11
---

# Code Review

> **In short:** Review exists to keep the codebase healthy, not to make the author perfect. Approve a change once it definitely improves overall code health, review small changes quickly, and say why, with the severity of each comment clear.

A second pair of eyes catches mistakes, spreads knowledge of the code, and keeps a codebase consistent. It also costs time on both sides, so how review is done matters as much as whether it is done. The most complete public statement of one team's practice is Google's engineering practices guide, which this article draws on. Other teams make different choices; the trade-offs are noted where they matter.

## The standard

Google's guide gives one senior rule: reviewers should favour approving a change once it "definitely improves the overall code health of the system", even if the change is not perfect.[^standard] The reasoning is a balance. If nothing ever gets approved, the code never improves and authors give up trying. If everything gets approved, quality erodes in small steps. The guide's phrase is that there is no perfect code, only better code, and a reviewer should seek continuous improvement rather than polish.[^standard]

The same page sets the limit: nothing in it justifies approving a change that definitely worsens code health, except in an emergency.[^standard] A change that adds a feature the project does not want can also be refused however well written it is.[^standard]

## What to look at

The guide's checklist is a good prompt for a first read.[^looking]

| Area | The question |
|---|---|
| Design | Do the pieces fit together, and does this change belong in this codebase? |
| Functionality | Does it do what the author meant, and is that good for users? |
| Complexity | Could another developer understand it? Is it more than it needs to be? |
| Tests | Are there tests at the right level, and would they fail if the code broke? |
| Over-engineering | Does it solve today's problem, not a speculated future one? |
| Naming and comments | Are names clear, and do comments say why rather than what? |
| Consistency and style | Does it follow the project's conventions? |
| Documentation | Are the docs, README and changelog updated? |

Design comes first because it is the hardest to change later. The guide also says to look at every line you are assigned to review and at the surrounding context, since a change can look fine in the diff and still be wrong for the file it lands in.[^looking] Mechanical checks such as formatting and lint belong in automation, not in a human's comments; see [Continuous Integration](../build_and_release/continuous_integration.md).

## Writing comments

The guide's comment advice is short.[^comments]

- Be kind, and explain your reasoning.
- Comment on the code, not the person.
- Balance explicit directions with pointing out a problem and letting the author decide, and encourage simplifying the code over explaining the complexity to you.[^comments]
- Mark minor points. A comment prefixed "Nit:" tells the author it is polish they may ignore, which saves them from guessing which comments block approval.[^standard]

A useful habit is to separate three kinds of comment in your own mind: a defect that must change, a suggestion the author may take, and a question. Saying which one it is prevents a round trip.

## Small changes, fast review

Large changes are reviewed worse. Google's guide lists the benefits of small ones: they are reviewed more quickly and more thoroughly, less likely to introduce bugs, less wasted if the direction is rejected, easier to merge, and simpler to roll back.[^small] The right size is one self-contained change that does one thing and includes its tests, and a reviewer may reject a change simply for being too large.[^small]

Speed matters for the same reasons. The guide says one business day is the maximum time to respond to a review request, and that slow review lowers team velocity, frustrates authors, and discourages cleanups and refactoring.[^speed] The exception is focus: if you are in the middle of a task, finish it before switching, because interruptions are costly.[^speed]

DORA's research, from a different angle, finds that working in small batches speeds feedback and makes problems easier to triage, which is the same argument applied to the whole pipeline.[^batches]

## Trade-offs and traps

- **Review as a gate versus review as a conversation.** Requiring approval before merge is common and gives a clear control, but it makes review latency part of delivery time. Trunk-based development describes two styles: committing straight to the trunk, which it presents as suiting very small teams, and a pull-request flow with short-lived branches.[^tbd] Neither is free.
- **Rubber-stamping.** A fast *looks good to me* on a 2,000-line diff is a ritual, not a review. Ask for it to be split.
- **Style wars.** If a style point is not in the project's guide or a linter, either add it or drop it.
- **Reviewing only the diff.** Check the files the diff does not show: callers, tests, and configuration.
- **Author blind spots.** Before requesting review, read your own diff once as a reviewer. It removes the embarrassing comments.

For tooling on branches and pull requests, see [Git Workflows and History](git_workflows_and_history.md) and the skills [change_review](../../../skills/engineering/practices/change_review/SKILL.md) and [pull_requests](../../../skills/engineering/practices/pull_requests/SKILL.md).

## References

[^standard]: Google, *The Standard of Code Review*, Google Engineering Practices. https://google.github.io/eng-practices/review/reviewer/standard.html (accessed 2026-12-11).
[^looking]: Google, *What to look for in a code review*, Google Engineering Practices. https://google.github.io/eng-practices/review/reviewer/looking-for.html (accessed 2026-12-11).
[^comments]: Google, *How to write code review comments*, Google Engineering Practices. https://google.github.io/eng-practices/review/reviewer/comments.html (accessed 2026-12-11).
[^small]: Google, *Small CLs*, Google Engineering Practices. https://google.github.io/eng-practices/review/developer/small-cls.html (accessed 2026-12-11).
[^speed]: Google, *Speed of Code Reviews*, Google Engineering Practices. https://google.github.io/eng-practices/review/reviewer/speed.html (accessed 2026-12-11).
[^tbd]: Paul Hammant, *Trunk Based Development: Introduction*. https://trunkbaseddevelopment.com/ (accessed 2026-12-11).
[^batches]: DORA, *Capabilities: Working in small batches*. https://dora.dev/capabilities/working-in-small-batches/ (accessed 2026-12-11).
