---
sensitivity: public
---

# Design It Twice

For an interface that matters and will be hard to change. The first idea is rarely the best one. Part of [module_design](SKILL.md).

1. **Frame it** for the maintainer: what any design must satisfy, what it depends on, and a rough code sketch to make that concrete. The sketch isn't a proposal.
2. **Draw up three or more designs that really differ,** each under its own constraint:
   - as few entry points as possible, one to three
   - as flexible as possible
   - the commonest call made trivial
   - built around swappable outside services, when there are any
3. **For each, give:** the interface (types, order of calls, error cases), an example of a caller using it, what it hides, how it handles its dependencies, and where it's strong and weak.
4. **Compare** them on how much each hides, where later changes would land, and where the seam sits.
5. **Recommend one,** or a mix, and say why. The maintainer wants a view, not a menu.

Separate agents give more varied designs, since none has seen the others. Use them when the decision is worth the cost ([delegate](../../../../core/skills/delegate/SKILL.md)). Otherwise draw them up one at a time, finishing each before starting the next.

## Sorting dependencies

| The module depends on | So |
|---|---|
| Pure computation or memory | merge freely and test directly |
| Something with a local stand-in (a database, files) | test with the stand-in, and keep it out of the interface |
| Your own service over the network | define a seam, with a network adapter for real use and an in-memory one for tests |
| Someone else's service | pass it in, and use a mock in tests |
