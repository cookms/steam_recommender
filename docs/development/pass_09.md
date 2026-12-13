# Pass 09 — Steam Review Ingestion

Status: **Planned**.

[Roadmap](../../DEVELOPMENT_PLAN.md) · [Current handoff](../../HANDOFF.md)

## Pass specification and acceptance

## Goal

Collect review-level data for a controlled subset of games.

Do not begin with the full catalog.

## Initial Scope

Select:

```text
top 500–2000 games by ownership
```

or another documented subset.

## Requirements

Review ingestion must support:

- pagination,
- cursor persistence,
- retries,
- rate limiting,
- checkpointing,
- partial resume,
- raw response caching,
- deduplication by `recommendation_id`.

## Output

```text
data/interim/reviews.parquet
```

## Critical Validation

Determine whether:

```text
ownership.user_id == review.steam_user_id
```

is a valid identity join.

Do not perform user-level enrichment until verified.

## Acceptance Criteria

- sampled reviews load correctly,
- app-level joins work,
- user-level identity compatibility is explicitly documented.
