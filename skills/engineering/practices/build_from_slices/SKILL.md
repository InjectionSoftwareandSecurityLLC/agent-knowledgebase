---
name: build_from_slices
description: >
  Carry out an agreed plan of small slices, alone or with several agents
  working at once, and bring it together on one branch. Use when a spec and
  its slices are approved and it's time to build.
sensitivity: public
wiki: []
external: []
---

# Build from Slices

**Use this when:** [spec_and_slices](../spec_and_slices/SKILL.md) has produced an approved plan. A single small change doesn't need this.

## Rules
- **Work what's unblocked.** The slices are a graph, not a list. Finishing one may free several.
- **One branch collects everything** and keeps passing its checks after every slice.
- **Build straight through once the plan is approved** (maintainer, 2026-12-11), with a short note as each slice is done. Stop for the maintainer only if the plan turns out wrong, or when a slice has to be seen before others build on it, such as the first look of a new app.
- **Check often, cheaply:** types and the one relevant test file as you go, the full suite at the end of each slice.
- **Point, don't paste.** Give an agent the spec, its slice and the commits to read, rather than retelling them.

## Steps
1. Read the spec and every slice. Note which can start now and which touch the same files.
2. Create the collecting branch from an up-to-date main.
3. **Alone:** take one unblocked slice, build it ([test_first](../test_first/SKILL.md) where the project has tests), run the checks, commit, tick it off, repeat.
4. **With agents** (when several unblocked slices share no files; [delegate](../../../../core/skills/delegate/SKILL.md) has the test for that, and the rules on how many, which model and the gate):
   1. Have shared questions about the code or a library answered once, in notes outside the repo that every agent can read.
   2. Give each slice its own agent, worktree and branch. The agent first confirms it started from the collecting branch.
   3. Before reporting, it brings in the latest collecting branch and passes the checks again.
   4. The lead reads the work, merges it and starts whatever that unblocked.
5. When every slice is in, review the whole branch against the spec ([change_review](../change_review/SKILL.md)), using a fresh agent if the work has to be accurate and you built it yourself, and fix what it finds in one pass.
6. Remove the worktrees, then tell the maintainer what was built, how it was checked, and anything left out. Pushing and merging to main are the maintainer's call.

## Decisions
- If two unblocked slices change the same files → do them one after the other.
- If a slice turns out to be wrong or too big → stop, fix the plan with the maintainer, then carry on.
- If unsure → grill the maintainer.
