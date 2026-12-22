---
title: Evaluating Model Systems
summary: "How to test software whose output varies: success criteria, a representative test set, graders from exact match to model-as-judge, and regression runs when anything changes."
sensitivity: public
skills:
  - ../../../skills/engineering/ai/write_evals/SKILL.md
external: []
last_verified: 2026-12-11
---

# Evaluating Model Systems

> **In short:** An evaluation (eval) is a test suite for a model-backed feature: a fixed set of inputs, a way to grade each output, and a score you can compare across changes. Define success in measurable terms first, build the set from real tasks including edge cases, use the cheapest reliable grader for each criterion, and re-run it whenever the prompt, model or retrieval changes.

Ordinary unit tests assert one exact output. A model's output varies from call to call and can be right in many different wordings, so the test has to measure *quality over a set* rather than equality on a case. Without that, every prompt change is a guess and every model upgrade is a leap of faith.

## Start with success criteria

The provider's testing guide says to define measurable success criteria before building evaluations, and its example turns a vague goal like *the model should classify sentiments well* into a target with an F1 score on a held-out test set of diverse examples, framed against the current baseline.[^evals] Its checklist for a good criterion is specific, measurable, achievable and relevant.[^evals] It lists common dimensions: task fidelity, consistency, relevance and coherence, tone and style, privacy preservation, context utilisation, latency and price, and notes that most use cases need several of them at once.[^evals]

Write the criteria as pass or fail thresholds you could check in code. Consider which failures hurt most: the guide's example of acceptable error severity is "90% of errors would cause inconvenience, not egregious error", and it adds that you would also define those terms.[^evals] A wrong answer that is rude and a wrong answer that leaks data are not the same cost.

## Build the test set

The guide's design principles: make evals task-specific, mirroring your real task distribution and including edge cases; automate grading where you can; and prefer more questions with slightly lower-signal automated grading over fewer, hand-graded ones.[^evals] Its edge-case examples include irrelevant or missing input data, overly long input, poor or harmful user input in chat settings, and ambiguous cases where even humans would not agree.[^evals]

Practical sources of cases:

- **Real inputs** from logs (scrubbed of personal data), which show the distribution you really face.
- **Past failures.** Every bug report becomes a permanent case.
- **Synthetic variations** of real cases, labelled by you rather than by the model you are testing.
- **Adversarial cases** for the failure modes in [Security of LLM Applications](security_of_llm_applications.md): your own defensive checks, not attack tooling.

Split the set. Tune prompts against one part, and keep a held-out part you look at rarely, so you can tell improvement from memorising the tuning cases. The same reasoning is the standard rule for any learned system: testing on the data you tuned on is a methodological mistake, which is why held-out sets exist.[^sk] See [Machine Learning Workflow Basics](machine_learning_workflow_basics.md).

## Choose a grader per criterion

The guide's ranking of graders: pick the fastest, most reliable, most scalable method that works.[^evals]

| Grader | Strength | Weakness |
|---|---|---|
| Code-based (exact match, string match, schema check, run the code) | "Fastest and most reliable", very scalable | Lacks nuance for judgements that are not rule-based |
| Another model as judge | Fast, flexible, scalable, handles nuance | Must be validated before you rely on it |
| Human | Most flexible and highest quality | Slow and expensive; avoid where possible |

[^evals] Use code wherever the answer can be checked in code: valid JSON that matches the schema, a required field present, the cited source id among the retrieved ones, generated code that passes its tests. Use a model grader for fuzzy qualities such as tone or faithfulness, and calibrate it against human labels on a sample before trusting it.

For a model grader the guide advises detailed, clear rubrics; empirical outputs such as "correct" or "incorrect" or a 1-to-5 scale rather than a purely qualitative one; and letting the grader reason before it scores. Its code comments add that it is generally best practice to evaluate with a different model from the one that generated the output.[^evals] A judge's own bias and variance are real, so spot-check its verdicts.

## A runnable harness

The core of an eval harness is small: cases, a model call, a check per case, a score. This version uses a fake model so it runs offline. Note what the failing case shows: the model's answer "nine" is semantically right, but the strict check marks it wrong. When an eval fails, decide first whether the *model* or the *check* is at fault.

<!-- check: run -->
```python
def fake_model(prompt):
    answers = {"2+2": "4", "capital of France": "Paris, France", "3*3": "nine"}
    return answers[prompt]


CASES = [
    {"id": "add", "input": "2+2", "check": lambda out: out.strip() == "4"},
    {"id": "geo", "input": "capital of France", "check": lambda out: "paris" in out.lower()},
    {"id": "mul", "input": "3*3", "check": lambda out: out.strip() == "9"},
]


def run_suite(model, cases):
    results = []
    for case in cases:
        out = model(case["input"])
        results.append((case["id"], case["check"](out), out))
    return results


results = run_suite(fake_model, CASES)
for case_id, ok, out in results:
    print(f"{'PASS' if ok else 'FAIL'} {case_id}: {out!r}")
passed = sum(ok for _, ok, _ in results)
print(f"{passed}/{len(results)} passed")
```

<!-- check: output -->
```text
PASS add: '4'
PASS geo: 'Paris, France'
FAIL mul: 'nine'
2/3 passed
```

For real models, constrain the output format (ask for a short structured answer, or use a tool schema) so that checks can be simple.

## Variance and sample size

Because outputs vary, one run of one case proves little. Run each case several times where cost allows, report the pass rate, and compare versions on the same cases. A small test set makes small differences meaningless: with only twenty cases, one flipped case moves the score five points. See [Probability and Estimation for Engineers](../fundamentals/probability_and_estimation_for_engineers.md) for how to reason about noise in a rate, and report an interval, not just a point.

## Evaluate the parts, not only the whole

An end-to-end score tells you something is wrong but not what. Where the system has stages, test each one: retrieval hit rate ([Retrieval and Embeddings](retrieval_and_embeddings.md)), tool-selection accuracy and argument validity in an agent loop ([Tools and Agents](tools_and_agents.md)), and format validity of the final answer. The OWASP guidance on LLM applications suggests assessing context relevance, groundedness and question-answer relevance separately for retrieval systems.[^owasp]

## Run it like CI

- Run the suite on every change to prompts, tool definitions, retrieval settings, or the model name or version.
- Keep results from prior runs and diff them case by case: an unchanged average can hide cases that flipped each way.
- Fail the build on a drop below your threshold, and keep a record of the exact prompt, model identifier and settings used for each run.
- Re-run before adopting a new model. Providers publish per-model guidance and tokenizers can change, which alters token counts and therefore cost and context fit.[^tok]
- Watch production too: log inputs (scrubbed), outputs and user feedback, and feed failures back into the test set. The guide lists user feedback and task-completion rates among the measures.[^evals]

## References

[^evals]: Anthropic, *Define success criteria and build evaluations*, Claude Platform Docs. https://platform.claude.com/docs/en/test-and-evaluate/develop-tests (accessed 2026-12-11).
[^sk]: scikit-learn developers, *Cross-validation: evaluating estimator performance*, scikit-learn documentation. https://scikit-learn.org/stable/modules/cross_validation.html (accessed 2026-12-11).
[^owasp]: OWASP Gen AI Security Project, *LLM01:2025 Prompt Injection*, section Prevention and Mitigation Strategies. https://genai.owasp.org/llmrisk/llm01-prompt-injection/ (accessed 2026-12-11).
[^tok]: Anthropic, *Token counting*, Claude Platform Docs. https://platform.claude.com/docs/en/build-with-claude/token-counting (accessed 2026-12-11).
