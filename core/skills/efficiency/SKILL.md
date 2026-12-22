---
name: efficiency
description: >
  The Efficiency Engine: find effort that ordinary software could do instead of
  agents (jobs repeated by hand, scripts rewritten per agent, manual fix-ups),
  log each as a candidate tool, app, API or service with its evidence, and let
  the maintainer decide. Use at the end of any multi-step or delegated piece of work,
  in or outside the knowledgebase, and whenever a job is done by hand for the
  third time.
sensitivity: public
wiki: []
external: []
---

# Efficiency Engine

**Use this when:** a piece of work ends (a session, a delegated run, a project task, in any repository), or you notice yourself or an agent doing the same job by hand again. Universal: it reviews work in the knowledgebase and every project the maintainer works on, but **its records live only in the knowledgebase** (maintainer, 2026-12-08). Never write efficiency notes, ledgers or candidate lists into another project's repository unless the maintainer asks for that project.

## Rules
- **Every review ends in the ledger.** Candidates go in the private ledger, `core/efficiency_ledger.md`, never only in a report or chat, and never in the project's own repo (unless the maintainer asks). Name the project in the candidate's evidence. A review that finds nothing still logs a dated line saying what was reviewed.
- **Evidence, not hunches.** Each candidate names where the effort was spent (agent reports, tool-call counts, session history, commits, repeated scripts) and roughly how much (calls, agents, hours, repeats).
- **Name the form.** Each candidate is one of: *tool* (a script agents or the lead run, per "Codify what repeats" in [workflow](../../conventions/workflow.md)); *app* (something the maintainer uses, like the figure review app); *API or service* (callable by agents or other programs, like the drawing engine); or *library function* (logic to share between tools).
- **The maintainer decides.** Agents log and recommend; nothing is built from the ledger without the maintainer's go-ahead, except small tool fixes that "Codify what repeats" already covers (log those as done).
- **Watch for these signals:** two or more agents writing the same helper; a lead fixing the same class of mistake by hand; a step every brief repeats; a judgement-free job given to a model; a fix-up script written twice; output that another program could consume if it had an interface.
- **Don't double-log.** Add evidence to an existing candidate rather than opening a new one.

## Steps
1. Gather the evidence for the work just finished: subagent reports ("helpers that could become tools", effort sections), the progress file, `git log` for the run, and session history (tool calls by name, repeated commands).
2. List each repeated or wasted effort and what normal software would do instead.
3. Look at the working environment too. Was something hard to find (add a pointer)? Did a mistake slip through that a check would catch (add the check, not a rule)? Was a tool's output wastefully long? Was needed information out of reach? Does a written rule change nothing (cut it)?
4. Check the ledger; add evidence to matching candidates, add new ones in its format, and mark any built since as done.
5. Tell the maintainer, in the end-of-work report, the new and strengthened candidates, and ask which, if any, to build or grill. **Each suggested tool gets a 3–5 sentence summary** (maintainer, 2026-12-08): what it's for, how it works (inputs, what it does, outputs), and who or what runs it. Keep the same summary in its ledger row.

## Decisions
- If a candidate is a small fix to an existing tool → do it now under "Codify what repeats", and log it as done.
- If it's a new app, API or service → log it and ask; ideas that need requirements go to a grill (tasks.md, "Ideas to explore later"). Once approved, it goes in the maintainer's app workspace ([workflow](../../conventions/workflow.md#rules)).
- If it's unclear whether software can do the job without judgement → log it as a question for the maintainer.
- If unsure → grill the maintainer.
