---
title: Technical Writing for Software
summary: "How to write the documents software needs: the four kinds of documentation, README and commit and doc-comment habits, and the style rules that make instructions easy to follow."
sensitivity: public
skills: []
external: []
last_verified: 2026-12-11
---

# Technical Writing for Software

> **In short:** Decide what a reader needs before you write. Someone learning needs a tutorial, someone with a task needs a how-to guide, someone checking a fact needs reference, and someone trying to understand needs explanation. Mixing them makes all four worse.

Most software documentation fails because it tries to be everything at once: a tutorial that pauses to explain design, a reference page that tells a story. The fix is not better prose. It is knowing which kind of page you are writing.

## Four kinds of documentation

The Diátaxis framework identifies four distinct needs and four matching forms: tutorials, how-to guides, technical reference and explanation.[^diataxis] Each has its own character.[^tut][^how][^ref][^exp]

| Form | Orientation | Reader's question | Tone |
|---|---|---|---|
| Tutorial | Learning | *teach me* | Guided; the reader does things and sees results |
| How-to guide | Goal | *how do I do X?* | Direct steps for a competent reader |
| Reference | Information | *what exactly is this?* | Accurate, complete, no opinion |
| Explanation | Understanding | *why is it this way?* | Discussion, context, trade-offs |

The framework's definitions: a tutorial is a guided experience and is always learning-oriented; a how-to guide is goal-oriented, guiding the reader through a problem or towards a result; reference is a technical description of the machinery and is information-oriented; and explanation is understanding-oriented.[^tut][^how][^ref][^exp]

The practical rule is to keep them apart. A how-to guide should not stop to explain why the tool works as it does; link to the explanation instead. A reference page should list every option in a predictable layout and leave the advice elsewhere. This knowledgebase follows the same split between its short skills (how-to) and its articles (explanation).

## The README

A README is the front door. Put these things, in this order, near the top:

1. What the project is, in a sentence or two, and what problem it solves.
2. How to install or build it, with commands that can be pasted and run.
3. The smallest working example, with its expected output.
4. Where to go next: full docs, how to report a problem, how to contribute, the licence (see [Open Source Licenses](open_source_licenses.md)).

State facts about the project rather than selling it. A reader who is deciding whether to use the tool needs what it does, what it needs, and its limits, in that order. Test the install commands on a clean machine, since documentation that has never been run is a common source of broken instructions.

## Writing that is easy to follow

Google's developer documentation style guide is a good, public reference. Its highlights include: be conversational and friendly without being frivolous; use second person ("you") rather than "we"; use active voice, so it is clear who performs the action; put conditions before instructions; use numbered lists for sequences and bulleted lists for most other lists; use sentence case for titles and headings; and use descriptive link text.[^google]

Some further habits that follow from the same goal:

- **One idea per paragraph, and the point first.** Readers skim; give them the conclusion before the detail.
- **Define a term once, then use it consistently.** Switching between "user", "customer" and "account" suggests three different things.
- **Prefer a concrete example to an abstract rule.** An example the reader can run is worth a paragraph of description.
- **Say what can go wrong.** A procedure that lists only the happy path leaves the reader stranded at the first error.
- **Date or version anything that will change.** *current as of version 3* lets the reader judge.
- **Cut.** Every sentence the reader skips costs a little trust in the ones that follow.

## Writing next to the code

Some writing lives in the source and is read in an editor or a browser, not in a docs site.

**Doc comments.** In Go, a doc comment is the comment immediately before a declaration, and it uses complete sentences; for types and functions it starts with a sentence naming the symbol.[^godoc] Python docstrings play the same role. Tools turn both into reference pages, so the comment is the reference entry and should say what the thing does and what it returns or raises, not repeat the name.

**Code comments.** Explain why, not what. If a comment restates the code, delete it or rename something.

**Commit messages.** A commit message is documentation for whoever runs `git blame` or `git bisect` in two years. A short subject says what changed; the body says why. See [Git Workflows and History](git_workflows_and_history.md).

**Changelogs.** These are written for people, not machines, and list notable changes for each version; see [Versioning and Changelogs](../build_and_release/versioning_and_changelogs.md).

**Decision records.** A short note that says what was decided and why preserves the reasoning long after the people have moved on; see [Architecture Decisions and Diagrams](../architecture/architecture_decisions_and_diagrams.md).

## Traps

- **Docs that drift.** Instructions in prose rot as code changes. Keep runnable examples in tests where you can, and treat a doc change as part of a feature change.
- **The curse of knowledge.** You cannot easily see what a newcomer does not know. Have someone new follow your guide, and fix where they stop.
- **A tutorial that is really a reference.** Listing every flag teaches nobody anything.
- **No audience.** Before writing, name who will read it and what they will do next.
- **Documentation as an afterthought.** Writing the README first, or the design note first, often exposes a confused design before any code exists.

## References

[^diataxis]: Daniele Procida, *Diátaxis: A systematic approach to technical documentation authoring*. https://diataxis.fr/ (accessed 2026-12-11).
[^tut]: Daniele Procida, *Diátaxis: Tutorials*. https://diataxis.fr/tutorials/ (accessed 2026-12-11).
[^how]: Daniele Procida, *Diátaxis: How-to guides*. https://diataxis.fr/how-to-guides/ (accessed 2026-12-11).
[^ref]: Daniele Procida, *Diátaxis: Reference*. https://diataxis.fr/reference/ (accessed 2026-12-11).
[^exp]: Daniele Procida, *Diátaxis: Explanation*. https://diataxis.fr/explanation/ (accessed 2026-12-11).
[^google]: Google, *Google developer documentation style guide: Highlights*. https://developers.google.com/style/highlights (accessed 2026-12-11).
[^godoc]: The Go Authors, *Go Doc Comments*. https://go.dev/doc/comment (accessed 2026-12-11).
