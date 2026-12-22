---
name: shared_language
description: >
  Keep one agreed word for each idea in a project, and a short record of why
  the hard-to-undo choices were made. Use when terms are fuzzy or clash, when
  starting a project, or when a decision would puzzle a later reader.
sensitivity: public
wiki: []
external: []
---

# Shared Language and Decision Records

**Use this when:** the same word means two things, two words mean the same thing, or a choice will look strange later without its reason.

## Rules
- **One word per idea.** Pick the best, list the rest as *avoid*, and use it everywhere: code, interface, docs, conversation.
- Define what a thing **is**, in a sentence or two. No implementation detail, and no general programming terms.
- **Challenge a clash when you hear it:** "the glossary says *release* means the whole album; do you mean the single?"
- **Test a definition with an awkward case** before settling it.
- **Check the claim against the code.** If they disagree, raise it.
- **Record a decision only when all three hold:** hard to undo, surprising without its reason, and chosen over a real alternative.

## Steps
Layouts for both files: [templates](templates.md).

1. Find the project's glossary and decision notes. If there are none, add a `GLOSSARY.md` when the first term is settled and `docs/decisions/` when the first decision is made, matching how the project keeps docs.
2. Write each term down when it's agreed, not in a batch later.
3. Write a decision as a title and one to three sentences: the situation, the choice, the reason. Add rejected options if someone will suggest them again.
4. When a decision changes, write the new one, say in it what was dropped and why, and delete the old one. Git keeps it.

## Decisions
- If one project has two areas that use a word differently → a glossary for each, and one line saying how they relate.
- If the project has a project skill (not included in this export) → link its glossary from there.
- If unsure → grill the maintainer.
