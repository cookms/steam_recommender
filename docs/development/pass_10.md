# Pass 10 — Review-Aware Features

Status: **Planned**.

[Roadmap](../../DEVELOPMENT_PLAN.md) · [Current handoff](../../HANDOFF.md)

## Pass specification and acceptance

## Goal

Use explicit feedback without contaminating the core evaluation design.

Potential item-level features:

```text
positive_fraction
review_count
median_playtime_at_review
positive_playtime_median
negative_playtime_median
recent_review_rate
```

Potential user-level signals, if identity join is valid:

```text
positive_review_history
negative_review_history
reviewed_genre_affinity
reviewed_developer_affinity
```

Potential interaction label:

```text
review_preference ∈ {-1, 0, +1}
```

## Key Experiment

Compare:

```text
M1 ownership
M2 ownership + playtime
M3 ownership + playtime + review preference
```

under the same evaluation protocol.
