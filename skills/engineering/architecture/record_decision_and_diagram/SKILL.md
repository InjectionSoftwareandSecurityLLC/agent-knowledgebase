---
name: record_decision_and_diagram
description: >
  Capture an architecture decision as an immutable ADR (context, decision,
  consequences) and draw the system in C4 at consistent levels. Use when making
  a significant architectural choice or when the system's shape needs a diagram.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/architecture/architecture_decisions_and_diagrams.md
external: []
last_verified: 2026-12-11
---

# Record a Decision and Draw a Diagram

**Use this when:** making an architecturally significant decision (structure, dependencies, interfaces, non-functional characteristics), or when someone needs to see the system's shape.

## Rules (ADRs)
- **One short Markdown file per decision,** numbered, in a `doc/adr/` folder in the repo, reviewed in the same PR as the change it justifies.
- **Sections:** Title, Status, Context, Decision, Consequences.
- **Record only significant decisions** — those affecting structure, dependencies, interfaces, or non-functional characteristics. Not routine choices.
- **State the decision in full sentences, active voice** ("We will ...").
- **List all consequences, not just the good ones** — positive, negative and neutral.
- **ADRs are immutable.** Changed your mind? Write a new ADR that supersedes the old (mark the old superseded with a reference). Never edit a decided one.

## Rules (C4 diagrams)
- **One level of abstraction per diagram:** system context (level 1), container (2), component (3), code (4). Don't mix a load balancer, a team and a class on one canvas.
- **The same element means the same thing on every diagram it appears on.**
- **Most work needs only levels 1 and 2;** drop to 3 for a complex container; generate level 4 or skip it.
- **Diagrams-as-text** where possible, so they diff and live beside the code. Delete diagrams that will rot (hand-drawn code-level ones).

## Steps
1. Decision made: create the next-numbered ADR; fill Context, Decision (active voice), Consequences (all of them); set Status.
2. If the shape changed, update or create the context and container diagrams; keep them at one level each.
3. Commit both with the change; supersede rather than edit when a later decision overrides this one.

## Decisions
- If the choice isn't architecturally significant, don't write an ADR; a code comment is enough.
- If a diagram would rot within weeks, generate it or don't draw it.
- If unsure, grill the maintainer.
