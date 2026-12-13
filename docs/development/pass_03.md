# Pass 03 — Evaluation Framework

Status: **Complete**.

[Roadmap](../../DEVELOPMENT_PLAN.md) · [Current handoff](../../HANDOFF.md)

## Implementation record

Deterministic per-user engaged holdouts, training-only item support, frozen validation/test, five ranking metrics, candidate exclusions, synthetic regression fixtures and the full-source dummy benchmark are implemented.

Evidence: [protocol](../evaluation_protocol.md), [JSON](../../reports/evaluation/catalog_order_dummy.json), and [CSV](../../reports/evaluation/catalog_order_dummy.csv). There are 73,084 users per stage and 27,201 candidate items. The 21 validation/23 test targets outside inventory remain in metric denominators. Historical validation: 92 tests and Ruff passed. Source normalization is reused via `audited_ownership_source()`; it does not assume the missing Pass 1 source tables exist.

## Pass specification and acceptance

## Goal

Build the evaluation framework **before** serious model development.

## Primary Split

Because the ownership dataset is a snapshot, use a per-user held-out ranking split.

Example:

```text
user library:
A B C D E F

train:
A B C D

validation:
E

test:
F
```

Initially use deterministic seeded random holdout per user unless interaction timestamps become available.

## Important Constraint

Owned-but-unplayed games should not automatically be treated as true negatives.

Create separate notions of:

```text
observed_owned
observed_engaged
held_out_positive
unobserved_candidate
```

## Metrics

Implement:

```text
Precision@K
Recall@K
HitRate@K
NDCG@K
MAP@K
```

Add later:

```text
coverage
novelty
diversity
popularity bias
```

## Baseline Candidate Rules

Recommendations should:

- exclude training interactions,
- exclude already-owned games for deployment-style recommendation,
- optionally evaluate "predict held-out library item" separately from "recommend new-to-user game".

Document this distinction carefully.

## Tests

Metric functions must have hand-computed test cases.

## Acceptance Criteria

A dummy recommender can be evaluated end-to-end and produce a saved metrics JSON/CSV artifact.
