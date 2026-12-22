---
title: Machine Learning Workflow Basics
summary: "The minimum ML literacy an application engineer needs when a problem calls for a trained model rather than an API: the train/validation/test split, what overfitting is and how holding out data detects it, picking a metric that matches the problem, and why most product problems don't need this."
sensitivity: public
skills:
  - ../../../skills/engineering/ai/write_evals/SKILL.md
external: []
last_verified: 2026-12-11
---

# Machine Learning Workflow Basics

> **In short:** Sometimes the right tool is a model trained on your data (a classifier, a recommender, a forecast), not a call to a language-model API. The workflow has a non-negotiable core: split your data into **training**, **validation** and **test** sets; train on one, tune on another, and measure on data the model has never seen, because a model that memorises its training data looks great and generalises terribly (*overfitting*). Choose a metric that matches the real cost of errors, and beat a simple baseline before trusting anything complex. Most product problems, though, are better served by rules or an existing API than by training a model.

An application engineer rarely trains models, but should recognise when a problem is a machine-learning problem and understand enough not to be fooled by a good-looking result.

## The split that makes results trustworthy

The central discipline is to **hold out data the model never sees during training**, because evaluating on data you trained on is meaningless — the model can simply memorise it. scikit-learn's documentation puts the failure plainly: a model can learn its training data perfectly yet "fail to predict anything useful on yet-unseen data". "This situation is called overfitting."[^cv] The fix is to "hold out part of the available data as a test set".[^cv]

Three sets, three jobs:
- **Training set** — the model learns from this.
- **Validation set** — you tune choices (hyperparameters, features, model type) against this. It exists because if you tune against the test set, "knowledge about the test set can 'leak' into the model and evaluation metrics no longer report on generalization performance."[^cv]
- **Test set** — touched once, at the end, for an honest estimate of performance on new data.

When data is scarce, **cross-validation** reuses it: split into *k* folds, train on *k*−1 and validate on the held-out fold, rotate, and average — a more stable estimate than a single split.[^cv]

## Pick the metric that matches the cost

Accuracy is often the wrong metric. On imbalanced data (99% of cases are negative), a model that always says "negative" scores 99% and is useless. Choose by what errors cost:
- **Precision** (of the things I flagged, how many were right) when false positives are expensive.
- **Recall** (of the real positives, how many I caught) when misses are expensive.
- **F1** balances the two; for ranking/recommenders, metrics like AUC or ranking measures fit better.
Decide which error hurts more *before* looking at results, and evaluate against a **baseline** (the trivial rule, the current system) so "good" is relative to something.

## Guardrails

- **Beat a dumb baseline first.** If a simple rule or a logistic regression does nearly as well as a complex model, ship the simple thing.
- **Watch for leakage** — any feature that encodes the answer (or information unavailable at prediction time) gives great offline scores and fails in production.
- **Data quality dominates.** Most real gains come from better, cleaner, more representative data, not a fancier model.
- **Models drift.** The world changes; monitor live performance and plan to retrain.

## When not to train a model

Most product problems don't need a trained model. Prefer, in order: a rule or heuristic if the logic is expressible; an existing API or pretrained model (including a language model) if one fits; and a model trained on your own data only when you have the labelled data, a clear metric, and a problem the simpler options can't handle. Training is a commitment to a data and retraining pipeline — take it on deliberately. The same held-out-data discipline underlies evaluating any model system, including LLM features ([evaluating model systems](evaluating_model_systems.md), [write evals](../../../skills/engineering/ai/write_evals/SKILL.md)).

## Footnotes

[^cv]: scikit-learn developers, *Cross-validation: evaluating estimator performance*, scikit-learn documentation. https://scikit-learn.org/stable/modules/cross_validation.html (accessed 2026-12-11).
