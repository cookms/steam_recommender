# Pass 06 — Implicit ALS

Status: **Planned**.

[Roadmap](../../DEVELOPMENT_PLAN.md) · [Current handoff](../../HANDOFF.md)

## Pass specification and acceptance

## Goal

Implement the first serious collaborative-filtering model.

Use an implicit-feedback matrix:

```text
users × games
```

Test interaction confidence definitions:

```text
ownership
binary played
log playtime
ownership + log playtime
lifetime + recent playtime
```

Tune a small set of:

```text
factors
regularization
iterations
confidence scaling
```

## Experiment Tracking

At minimum save:

```text
run_id
model
parameters
data version
Recall@K
NDCG@K
coverage
training time
```

MLflow may be introduced here if useful, but plain structured experiment files are acceptable first.

## Acceptance Criteria

- reproducible training,
- serialized model,
- benchmark table,
- documented best configuration.
