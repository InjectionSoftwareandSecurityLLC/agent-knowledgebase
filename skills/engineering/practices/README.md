---
sensitivity: public
---

# Practices

How to work on code in any language or project: design, test, debug, review. Adapted from Matt Pocock's skills ([credit and licence](../../../core/third_party/mattpocock_skills.md)). A project's own conventions win over these.

**From idea to finished change:** settle the terms and decisions ([grill](../../../core/skills/grill/SKILL.md), shared_language) → try what's unclear (prototyping) → plan it (spec_and_slices) → build it (build_from_slices, test_first) → check it (change_review) → hand it over (pull_requests). Small changes skip most of this.

| Skill | Use when |
|---|---|
| [diagnosing_bugs](diagnosing_bugs/SKILL.md) | Something is broken, flaky or slow and the cause isn't obvious |
| [test_first](test_first/SKILL.md) | Building or fixing something with tests, or judging whether a test is worth keeping |
| [module_design](module_design/SKILL.md) | Designing or reshaping a module's interface, or code is hard to test or change |
| [find_refactors](find_refactors/SKILL.md) | Code is hard to change or follow, and the question is where to start |
| [prototyping](prototyping/SKILL.md) | A design question is quicker to answer by trying it than by discussing it |
| [change_review](change_review/SKILL.md) | Reviewing a diff, branch or pull request before it lands |
| [pull_requests](pull_requests/SKILL.md) | Writing a pull request, or sorting out merge conflicts |
| [track_work](track_work/SKILL.md) | Recording a project's planned work in issues or files, and finding what's next |
| [shared_language](shared_language/SKILL.md) | Terms are fuzzy or clash, or a hard-to-undo decision needs its reason recorded |
| [guardrails](guardrails/SKILL.md) | Setting up commit checks, CI checks, or blocks on destructive commands |
| [incoming_requests](incoming_requests/SKILL.md) | Going through issues or pull requests other people sent |
| [project_docs](project_docs/SKILL.md) | Writing or repairing a README, guide or docs site |
| [spec_and_slices](spec_and_slices/SKILL.md) | A feature or refactor is too big for one sitting and needs a plan |
| [build_from_slices](build_from_slices/SKILL.md) | The plan is approved and it's time to build it, alone or with agents |
| [use_git](use_git/SKILL.md) | Committing, integrating, rewriting history safely, or recovering lost work |
| [measure_performance](measure_performance/SKILL.md) | Something is slow, or a change is justified by speed |
| [work_in_unfamiliar_code](work_in_unfamiliar_code/SKILL.md) | Starting work in a codebase you did not write |
| [write_tests_for_legacy_code](write_tests_for_legacy_code/SKILL.md) | Code that must change has no tests |
