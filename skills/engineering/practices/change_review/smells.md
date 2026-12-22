---
sensitivity: public
---

# Code Smells

For the smells step of [change_review](SKILL.md). Each is a judgement call, and the project's own standards win. The names come from Martin Fowler's *Refactoring*, as listed in Matt Pocock's `code-review`.

| Smell | What it looks like | Usual fix |
|---|---|---|
| Mysterious name | The name doesn't say what it does or holds | Rename. If no honest name comes, the design is unclear |
| Duplicated code | The same logic in more than one place in the change | Pull it out and call it from both |
| Feature envy | Code that uses another object's data more than its own | Move it to that data |
| Data clumps | The same few fields always travel together | Make them one type |
| Primitive obsession | A bare string or number standing in for a real concept | Give the concept a small type |
| Repeated switches | The same branching on the same type, again and again | One shared map, or let each type answer for itself |
| Shotgun surgery | One change means small edits in many files | Gather what changes together |
| Divergent change | One file is edited for unrelated reasons | Split it by reason |
| Speculative generality | Options and hooks nobody asked for | Delete until needed |
| Message chains | `a.b().c().d()` | Hide the walk behind one method |
| Middle man | A class that mostly passes calls on | Call the real target |
| Refused bequest | A subclass that ignores most of what it inherits | Hold the object instead of inheriting |
