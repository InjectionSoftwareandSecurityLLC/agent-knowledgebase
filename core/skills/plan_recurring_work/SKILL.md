---
name: plan_recurring_work
description: >
  Design something that happens again and again (a weekly routine, a release
  checklist, a scheduled job, an agent that reacts to events) so it runs with
  the least of the maintainer's attention. Use when the maintainer repeats a chore or
  wants something automated or scheduled.
sensitivity: public
wiki: []
external: []
---

# Plan Recurring Work

**Use this when:** the same work comes round repeatedly. The [Efficiency Engine](../efficiency/SKILL.md) finds such work in what agents do; this skill designs the routine once it's worth having.

## Rules
- **Describe the routine before choosing tools.** It may need no AI, no schedule and no approval step. Add each only where the interview shows a need.
- **Prefer an event to a clock.** "When a new release appears" beats "check every morning", when the event can be seen.
- **Ask late, and once.** Do everything possible first, then bring the maintainer a decision ready to make: what was done, why, what's recommended, and a link to the thing itself.
- **Brakes before speed.** Add one trigger at a time, with the maintainer checking every result. Loosen only as it proves itself.
- **Cap every retry.** After a few failed tries it stops and tells someone.
- **A run remembers only what was written down.** Say where it records what it did.
- **Publishing, sending, paying and deleting always need the maintainer's yes,** unless they've said otherwise for that routine.

## Steps
1. Interview ([grill](../grill/SKILL.md)): what starts it, what it uses, what it produces, who sees it, what can go wrong, how often it happens, how long it takes by hand.
2. Write it on one page: **starts when** · **steps** (who or what does each) · **maintainer decides** · **done when** · **if it fails** · **records in**.
3. Test the page: could someone carry it out without asking a question? If not, keep asking.
4. Do it by hand once from the page and correct it.
5. Build it only if it saves more than it costs. Start with the brakes on.

## Decisions
- If it's a checklist a person follows → leave it as a skill in its domain.
- If it acts on a code repository → [repo_automation](../../../skills/engineering/build_and_release/repo_automation/SKILL.md).
- If it needs a program → log it in the efficiency ledger and let the maintainer decide.
- If unsure → grill the maintainer.
