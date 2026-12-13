# Pass 11 — Hybrid Recommendation

Status: **Planned**.

[Roadmap](../../DEVELOPMENT_PLAN.md) · [Current handoff](../../HANDOFF.md)

## Pass specification and acceptance

## Goal

Combine collaborative and content signals.

Initial score:

```text
hybrid_score =
    alpha * collaborative_score
    + beta * content_score
    + gamma * popularity_score
```

Tune weights on validation data.

## Cold Start

Explicitly support:

### New user

Use:

```text
popular games
+
preference onboarding
```

### New item

Use:

```text
metadata/content similarity
```

### Sparse user

Blend:

```text
content
+
popularity
+
CF
```

based on interaction count.

## Acceptance Criteria

Hybrid evaluation results are compared against ALS and content-only baselines.
