---
name: handoff
description: >
  Decide what to do with a conversation at the end of a phase (carry on,
  compact, clear, delegate or hand off), and write a handoff another agent,
  tool or person can start from. Use when switching tool, project or person,
  or when a session is getting long.
sensitivity: public
wiki: []
external: []
---

# Hand Off Work

**Use this when:** one phase of work has ended, or the work is moving somewhere this conversation can't go. Inside the knowledgebase, `core/tasks.md`, commits and grill notes already carry work between sessions, so a separate handoff is rarely needed.

## Rules
- **Decide between phases, not in the middle of one.** Mid-phase, carry on.
- **Every summary loses something.** Keep the original conversation whenever the next phase needs the reasoning, not only the result.
- **Write decisions to files as they're made.** Then no choice below can lose them.

## What to do at the end of a phase
Take the first that fits:
1. **Carry on:** the next phase needs the reasoning from this one, or there's plenty of room left. Interview into building is the usual case.
2. **Clear:** nothing here matters to what comes next.
3. **Hand off:** the work is moving to another tool, project or person, or it's a side task that would derail this one.
4. **Delegate:** it can run without the maintainer ([delegate](../delegate/SKILL.md) covers whether and how).
5. **Compact:** everything else. Say what the next phase is, so the summary keeps what it needs.

## Steps: writing a handoff
1. Ask what the next session is for, if it isn't clear, and write only for that.
2. Start with the date and time, and a line saying that state may have moved on, so check branches, issues and files before acting.
3. Cover: the goal, what's done, decisions and their reasons, what was tried and failed, what's next, what's waiting on someone, and which skills to open.
4. Link to specs, commits and issues instead of retelling them.
5. Take out secrets and personal or client details ([sensitivity](../../conventions/sensitivity.md)).
6. Save it outside the project unless the maintainer wants it kept, and give its full path.

## Decisions
- If the reader can't open the linked files → include the parts they need.
- If it goes to a person rather than an agent → lead with what they must do or decide.
- If unsure → grill the maintainer.
