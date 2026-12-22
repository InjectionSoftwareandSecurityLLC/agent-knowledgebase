---
sensitivity: public
---

# Skills vs. Wiki

## The test

| | Skill | Wiki article |
|---|---|---|
| Answers | *What do I do? How does the maintainer want it done?* | *What is true? How does it work? Why?* |
| Contains | Procedures, preferences, conventions, decision rules, checklists | Facts, history, explanations, comparisons, research, citations |
| Changes when | The maintainer's preferences change | The facts change |
| Size | Aim for ~150 lines; never over 500 | As long as the topic deserves |
| Read by | Agents first, people second | People first, agents second |

**The quick check:** *Would this still be true if the maintainer's preferences changed?*
**Yes**, so it goes in the wiki. **No**, so it goes in a skill.

## Paired topics

A topic can have **both**. The test sorts *content*, not topics.

> *The wiki is the menu; the skill is the order.*

Example: **building Go binaries**.

- The **skill** holds the current chosen procedure: "run `go build` with these flags, tag releases like this."
- The **wiki article** holds the whole option space: every relevant flag, cross-compiling for every architecture, cgo caveats, and why each one works the way it does.

When the requirements change ("now build for every architecture"), the agent updates the skill **from the wiki article**, with no new research. That's the payoff.

Paired files always link to each other ([linking](linking.md)).

## Keeping them clean

- If a skill starts explaining *why*, move that text to the wiki.
- If a skill passes ~150 lines, check whether it's carrying wiki material or is really two skills. If neither, it may grow, but never past 500 lines.
- A wiki article may need to show *how* something is done (a worked example, a command). That's fine. It shouldn't turn into the maintainer's procedure, though. The procedure belongs in the skill.
