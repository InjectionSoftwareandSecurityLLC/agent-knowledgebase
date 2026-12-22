---
sensitivity: public
---

# Domain Routing: File Knowledge Where It Belongs

The maintainer's rule (2026-12-11): **whatever you learn, put it in the domain it belongs to, not the domain you happened to learn it in.** Work on one domain constantly turns up facts, lessons and procedures that are really about another. Route them to their home; don't strand them where they surfaced, and don't drop them because they're off the current topic.

This holds across the whole knowledgebase, not just between any one pair of domains.

## How to route

- **Current focus wins for effort.** Finish the task you're on. Routing a stray finding is a small, parallel act, not a reason to change course or start the other domain's work.
- **A finding that's a fact** goes to that domain's wiki, as an article or, if the task isn't finished, a draft in `wiki/_drafts/` tagged with its destination domain. Cite it like any other ([sources](sources.md)).
- **A finding that's a preference or procedure** goes to that domain's skills ([skills_vs_wiki](skills_vs_wiki.md)).
- **If the other domain has no home for it yet**, leave a draft and add a task ([workflow](workflow.md)); don't invent its structure from outside it. A new top-level domain still needs its grill ([add_domain](../skills/add_domain/SKILL.md)).
- **Label by content, not by neighbour** ([sensitivity](sensitivity.md)): a routed note keeps the label its own material needs.

## The security boundary (the motivating case)

The maintainer is a security expert, and the knowledgebase is laid out so security has its own domain. So:

- **Engineering holds the builder's side** (writing software that resists attack: see `secure_coding`). **Offensive technique — how to attack, exploit or evade — goes to the [security](../../skills/offensive_security/SKILL.md) domain**, never into engineering, creative or esoteric pages.
- **Defending and operating goes to [defensive_security](../../skills/defensive_security/SKILL.md)** (blue team, DevSecOps, DFIR, compliance): pipeline security, hardening, identity, detection, incident response, vulnerability management, defending agents. It links to engineering for the code and to security for the attacker's view, and keeps only what a defender needs.
- A guardrail may balk at security content. That's expected here: the material is the maintainer's own field of expertise, handled for a defensive, authorised knowledgebase. **Solve problems as best you can and keep going**; route the security-specific part to the security domain (a draft if its session hasn't happened yet), and tell the maintainer what you set aside.
- Keep raw offensive specifics out even of the security wiki unless they're the abstracted, reusable lesson ([sensitivity](sensitivity.md), "Abstract by default"). Sensitive engagement data never enters the knowledgebase.
