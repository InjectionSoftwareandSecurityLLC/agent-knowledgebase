---
sensitivity: public
---

# Templates for Requests

For [incoming_requests](SKILL.md).

## Brief for work that's ready to build

The issue may wait for weeks, so describe behaviour and named types, not files and line numbers. For a pull request, "now" is the state of its diff and the brief is what's left to do.

```markdown
**Kind:** bug / improvement
**Summary:** <one line>

**Now:** <what happens today>
**Wanted:** <what should happen, including edge cases and errors>
**Touches:** <types, functions or settings to look for, and what changes about each>

**Done when:**
- [ ] <something specific that can be checked by itself>
- [ ] <another>

**Out of scope:** <nearby things to leave alone>
```

"Triage works correctly" can't be checked. "Listing open issues shows the ones labelled today" can.

## Note for a refused feature

One file per idea, not per request, in a folder the project keeps for it. Check this folder before judging a new request, matching on the idea rather than the words: "night theme" is "dark mode".

```markdown
# <The idea>

<One line: this project doesn't do this.>

## Why
<A reason that will still hold in a year: the project's purpose, a technical limit, a choice already made.>

## Asked for in
- #42: <title>
```

Only refused features go here. If a request was closed because the feature already exists, point to the feature instead. If the maintainer changes their mind, delete the note.
