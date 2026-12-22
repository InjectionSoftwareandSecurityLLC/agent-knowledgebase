---
name: write_evals
description: >
  Turn "is the model good enough?" into a measured question: a held-out set of
  real cases, a metric that matches the cost of errors, a baseline, and an
  automated score. Use before and throughout building any model system.
sensitivity: public
wiki:
  - ../../../../wiki/engineering/ai/evaluating_model_systems.md
  - ../../../../wiki/engineering/ai/machine_learning_workflow_basics.md
external: []
last_verified: 2026-12-11
---

# Write Evals

**Use this when:** starting any model feature, and before changing a prompt, model or pipeline.

## Rules
- **Define measurable success criteria before building** — specific, measurable, achievable, relevant; framed against the current baseline.
- **Evaluate on held-out data the system never saw.** Never score on examples used to build the prompt/model, or the result is meaningless (overfitting).
- **Pick a metric that matches the cost of errors,** not accuracy by default: precision when false positives hurt, recall when misses hurt, F1 to balance; for generation, a graded rubric or an LLM-judge with spot-checks.
- **Use real, diverse cases,** including the hard and adversarial ones you've actually seen, not just happy-path examples.
- **Automate the score** so it runs on every change and gives one comparable number; keep the eval set in version control.
- **Beat a baseline** (trivial rule / current system) before trusting a complex approach.
- **Guard against leakage** — no case or feature that encodes the answer.

## Steps
1. Write down the success criterion and the baseline to beat.
2. Collect a held-out set of real, diverse cases with expected outcomes (include known failures).
3. Choose the metric(s) from the cost of each error type, decided before seeing results.
4. Automate scoring; record the baseline number.
5. Re-run on every prompt/model/pipeline change; ship only improvements; expand the set as new failures appear.

## Decisions
- If accuracy looks high on imbalanced data → it's probably the wrong metric; use precision/recall/F1.
- If a change "feels better" but the eval didn't move → don't ship it on feel.
- If unsure → grill the maintainer.
