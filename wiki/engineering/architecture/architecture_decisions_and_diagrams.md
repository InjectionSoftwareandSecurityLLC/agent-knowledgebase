---
title: Architecture Decisions and Diagrams
summary: "Two lightweight habits that keep architecture legible: recording each significant decision as an immutable ADR with its context and consequences, and drawing the system at a few consistent levels with the C4 model."
sensitivity: public
skills:
  - ../../../skills/engineering/architecture/record_decision_and_diagram/SKILL.md
external: []
last_verified: 2026-12-11
---

# Architecture Decisions and Diagrams

> **In short:** The expensive thing to lose is not the design but *why* it is that way. Record each significant decision as a short, dated, immutable **Architecture Decision Record** — context, the decision, and the consequences, good and bad. Draw the system with the **C4 model** at a few consistent zoom levels (context, container, component) so a diagram means the same thing to everyone. Both are cheap, text-friendly, and version-controlled next to the code.

A system is understood through its decisions and its shape. Two small practices capture both without ceremony.

## Architecture Decision Records

Months later someone finds a past decision and, "[w]ithout understanding the rationale or consequences", can only blindly keep it or blindly change it — both dangerous.[^why] An ADR prevents that. Michael Nygard's formulation: "[a]n architecture decision record is a short text file in a format similar to an Alexandrian pattern",[^adr] one file per decision, kept in the repository.

Record only the decisions that matter: Nygard keeps records for "architecturally significant" decisions, "those that affect the structure, non-functional characteristics, dependencies, interfaces, or construction techniques".[^sig] A typical ADR has a title, a **Status**, a **Context**, the **Decision**, and the **Consequences**.

- **Status.** A decision "may be 'proposed' if the project stakeholders haven't agreed with it yet, or 'accepted' once it is agreed."[^status] Later it may become deprecated or superseded by another ADR.
- **Context** states the forces at play — the situation that makes a decision necessary.
- **Decision** is stated "in full sentences, with active voice. 'We will …'"[^decision]
- **Consequences** describe the resulting context. Crucially, "[a]ll consequences should be listed here, not just the 'positive' ones",[^cons] because a decision has positive, negative and neutral effects that all shape the project's future.[^cons]

The rule that gives ADRs their value: **they are immutable.** You do not edit an old ADR when you change your mind; you write a new one that supersedes it. The trail of superseded records is the history of the architecture. Numbered files (`0001-use-postgres.md`, `0002-…`) in a `doc/adr/` folder, reviewed like code, are enough.

## Diagrams: the C4 model

Most architecture diagrams fail the same way: boxes and lines with no agreed meaning, mixing a load balancer, a team and a class on one canvas. The C4 model fixes this by giving "a common set of abstractions … to describe the static structure of a software system".[^c4] The abstractions nest:

> A software system is made up of one or more containers (applications and data stores), each of which contains one or more components, which in turn are implemented by one or more code elements.[^c4]

That yields a small hierarchy of diagrams, each a zoom level of the last:

| Level | Diagram | Shows | Audience |
|---|---|---|---|
| 1 | System context | Your system as one box, its users and the other systems it talks to | Everyone, including non-technical |
| 2 | Container | The deployable/runnable units (apps, services, databases) inside your system | Technical people across teams |
| 3 | Component | The major parts inside one container | Developers on that container |
| 4 | Code | Classes/interfaces inside a component (rarely drawn by hand; generate it) | Only when it earns its keep |

The discipline is **one level of abstraction per diagram**, and the same element means the same thing on every diagram it appears on. Most teams need only levels 1 and 2 most of the time; drop to 3 for a complex container, and leave 4 to the IDE.

## Keeping them honest

- **ADRs and diagrams live in the repo**, in text where possible (Markdown ADRs; diagrams-as-text so they diff). A decision changes → a new ADR, reviewed in the same PR as the change.
- **Diagrams drift.** A high-level context/container diagram changes slowly and is worth keeping; a hand-drawn code-level diagram rots in a week — generate those or don't draw them.
- A new ADR often pairs with the work that implements it; see [recording a decision and drawing a diagram](../../../skills/engineering/architecture/record_decision_and_diagram/SKILL.md). For the forces an ADR weighs, see [coupling, cohesion, and boundaries](coupling_cohesion_and_boundaries.md) and [architectural styles](architectural_styles.md).

## Footnotes

[^why]: Michael Nygard, *Documenting Architecture Decisions*, 2011 (the problem of lost rationale). https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions (accessed 2026-12-11).
[^adr]: Michael Nygard, *Documenting Architecture Decisions*, 2011. https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions (accessed 2026-12-11).
[^sig]: Nygard, *Documenting Architecture Decisions* (Decision section). https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions (accessed 2026-12-11).
[^status]: Nygard, *Documenting Architecture Decisions* (Status). https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions (accessed 2026-12-11).
[^decision]: Nygard, *Documenting Architecture Decisions* (Decision, active voice). https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions (accessed 2026-12-11).
[^cons]: Nygard, *Documenting Architecture Decisions* (Consequences). https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions (accessed 2026-12-11).
[^c4]: Simon Brown, *C4 model*, Abstractions. https://c4model.com/abstractions (accessed 2026-12-11).
