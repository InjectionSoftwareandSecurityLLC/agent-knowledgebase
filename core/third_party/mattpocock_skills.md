---
sensitivity: public
---

# Matt Pocock's Skills: Credit and Licence

Some skills here are adapted from Matt Pocock, *Skills for Real Engineers*, GitHub, 2026. https://github.com/mattpocock/skills (commit `1fffdf0`, accessed 2026-12-10). They were rewritten to fit this knowledgebase: shorter, without the issue-tracker setup, and without automatic subagents.

| Here | From |
|---|---|
| [diagnosing_bugs](../../skills/engineering/practices/diagnosing_bugs/SKILL.md) | `engineering/diagnosing-bugs` |
| [test_first](../../skills/engineering/practices/test_first/SKILL.md) | `engineering/tdd` |
| [module_design](../../skills/engineering/practices/module_design/SKILL.md) | `engineering/codebase-design` |
| [find_refactors](../../skills/engineering/practices/find_refactors/SKILL.md) | `engineering/improve-codebase-architecture` |
| [build_from_slices](../../skills/engineering/practices/build_from_slices/SKILL.md) | `engineering/implement`, `implement-spec` |
| [repo_automation](../../skills/engineering/build_and_release/repo_automation/SKILL.md) | `in-progress/software-factory` |
| [prototyping](../../skills/engineering/practices/prototyping/SKILL.md) | `engineering/prototype` |
| [change_review](../../skills/engineering/practices/change_review/SKILL.md) | `engineering/code-review` |
| [spec_and_slices](../../skills/engineering/practices/spec_and_slices/SKILL.md) | `engineering/to-spec`, `to-tickets` |
| [shared_language](../../skills/engineering/practices/shared_language/SKILL.md) | `engineering/domain-modeling` |
| [guardrails](../../skills/engineering/practices/guardrails/SKILL.md) | `misc/setup-pre-commit`, `misc/git-guardrails-claude-code`, `in-progress/setup-ts-deep-modules`, `engineering/retro` |
| [incoming_requests](../../skills/engineering/practices/incoming_requests/SKILL.md) | `engineering/triage` |
| [human_steps](../../skills/engineering/build_and_release/human_steps/SKILL.md) | `engineering/wizard` |
| [teach](../skills/teach/SKILL.md) | `productivity/teach` |
| [map_big_work](../skills/map_big_work/SKILL.md) | `engineering/wayfinder` |
| [ask_someone](../skills/ask_someone/SKILL.md) | `productivity/to-questionnaire` |
| [plan_recurring_work](../skills/plan_recurring_work/SKILL.md) | `in-progress/loop-me`, `in-progress/software-factory` |
| [pull_requests](../../skills/engineering/practices/pull_requests/SKILL.md) | `engineering/pr` (its visuals come from Dex Horthy's `show-me`, Humanlayer), and the archived merge-conflict guide |
| [track_work](../../skills/engineering/practices/track_work/SKILL.md) | `engineering/setup-matt-pocock-skills` and its tracker guides |
| [commit_hooks](../../skills/engineering/languages/typescript/commit_hooks/SKILL.md) | `misc/setup-pre-commit` |
| [package_boundaries](../../skills/engineering/languages/typescript/package_boundaries/SKILL.md) | `in-progress/setup-ts-deep-modules` |
| [partial_test_data](../../skills/engineering/languages/typescript/partial_test_data/SKILL.md) | `misc/migrate-to-shoehorn` |
| [write_for_agents](../skills/write_for_agents/SKILL.md), parts of [write_skill](../skills/write_skill/SKILL.md) | `productivity/writing-for-agents`, `engineering/retro` |
| [handoff](../skills/handoff/SKILL.md) | `productivity/handoff`, `engineering/ask-matt` (its guide to phase boundaries) |
| Parts of [efficiency](../skills/efficiency/SKILL.md) and [workflow](../conventions/workflow.md) | `engineering/retro`, `productivity/wait-what` |
| Parts of [grill](../skills/grill/SKILL.md) | `productivity/grilling` |

**Copied nearly as they were,** with a credit line: `human_steps/guide_template.sh`, `diagnosing_bugs/person_loop_template.sh`, `package_boundaries/dependency_cruiser.config.cjs`.

**Nothing separate was needed for** (checked twice, 2026-12-10): `grill-me` and `grill-with-docs` (grill with shared_language); `ask-matt`'s routing (our routers, and the order in the practices index); `chief-of-staff` (delegate, the task list, the wiki); `claude-handoff` (handoff and delegate; it only adds a command to start a background session); `research` (ours is stricter about sources).

To look for later improvements, compare the upstream folders with that commit. Changes are brought over by hand, never installed over these files.

## Licence

```text
MIT License

Copyright (c) 2026 Matt Pocock

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
