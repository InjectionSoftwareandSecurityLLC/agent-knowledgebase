---
sensitivity: public
---

# The Refactor Report

For [find_refactors](SKILL.md), when there are several candidates. One self-contained HTML page, saved outside the project.

- **Top:** project, date and a small key (box = module, dashed line = seam, red arrow = something leaking through, heavy box = deep module). No introduction.
- **A card for each candidate:** a short title naming the change; its strength; the files; **before and after side by side**; one sentence on the problem; one on the change; up to six very short gains ("tests hit one interface", "four wrappers deleted"). If it goes against a recorded decision, say so in a marked line.
- **End:** the one to do first, and one sentence why.

**The pictures carry it.** If one needs a paragraph to explain it, redraw it. Choose what fits:

| To show | Draw |
|---|---|
| A tangle of calls | a flow graph, with leaks in red |
| Too many round trips | a sequence diagram, before and after |
| A call passing through layers that do nothing | stacked thin bands, then one thick one |
| An interface as big as its code | two bars per module: what callers see, and what it does |
| Many small pieces becoming one | nested boxes, then one box with the pieces faint inside |

Draw inline, or include the library in the page, so it opens offline. Keep private project details on the maintainer's machine.
