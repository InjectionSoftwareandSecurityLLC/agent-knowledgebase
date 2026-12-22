---
sensitivity: public
---

# Projects Are Not the Knowledgebase

The maintainer's own repositories and the knowledgebase are separate things, and the standards here do not reach into them (maintainer, 2026-12-11).

## The rule

- **A project is a project; it is not the KB.** The maintainer's repos — public or private — are reference material: a place to learn the domain's real needs and a jump-off point for what the guidance should cover. They are *not* maintained to KB standards.
- **The KB may hold knowledge *about* a project** — how it's laid out, how to work in it, its gotchas (see the projects (not included in this export) maps). That is documentation, not a mandate to change the project.
- **New standards apply to a live repo only when the maintainer is actively working on that repo using the KB.** Writing or updating a skill or article never licenses a pass over a repo to "bring it up to standard."
- **Projects modernize over time, at their own pace.** As the maintainer works on a given project, it gets brought toward whatever the KB standard is *at that time* — not retroactively, and not all at once.

## What this means in practice

- When a build or review finds a repo diverging from current guidance (unpinned deps, missing timeouts, a secret in client code, a container running as root), that is **evidence the guidance is grounded in real code — not a bug list to go fix.** Record it in the grill notes or the relevant skill's decisions as the *reason* for a rule; do not open cleanup work on the repo.
- A genuinely security-relevant finding is still worth *telling* the maintainer about, so they can decide — but deciding is theirs, and any fix waits until they choose to work that repo (and still needs a push OK per [git](git.md)).
- This keeps the KB's accuracy honest (guidance reflects what good looks like now) without the KB silently rewriting the maintainer's shipped work.

## Related

- [domain_routing](domain_routing.md) — filing knowledge where it belongs.
- [sources](sources.md) — the maintainer's code is a source to learn from, held to the same accuracy bar as any other.
