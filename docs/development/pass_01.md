# Pass 01 — Ownership Dataset Ingestion

Status: **Partial — preparation complete; real canonical source tables outstanding**.

[Roadmap](../../DEVELOPMENT_PLAN.md) · [Current handoff](../../HANDOFF.md)

## Implementation record

Download and preview preparation, synthetic canonical ingestion tests, and full-source audit prerequisites are implemented. This pass is NOT fully complete: the four real normalized source tables listed below have not been delivered. Later passes use the shared audited raw-source interface and their own evaluation split files.

Evidence: [source audit](../ownership_source_audit.md), [synthetic ingestion contract](../ownership_ingestion.md), and [interaction policy](../interaction_policy.md). The source is pinned at `d31fadbdcea69f26d3a3a6515607be1a23293303`; user IDs are anonymized; minute units and recent defaults were corroborated later. Preserve raw CSVs unchanged. Real source preparation is distinct from the independent, gitignored previews and tracked synthetic fixtures.

## Pass specification and acceptance

## Goal

Create a reliable, typed ingestion pipeline for the ownership/play-history dataset.

## Tasks

1. Inspect all source files.
2. Document exact source schemas.
3. Normalize column names.
4. Normalize `app_id`.
5. Normalize `user_id`.
6. Validate uniqueness assumptions.
7. Identify nulls and malformed rows.
8. Write canonical parquet files.
9. Create a small sampled fixture dataset under `data/sample/`.
10. Add schema tests.

## Required Questions to Answer

- Is `user_id` an actual SteamID or an anonymized identifier?
- Are `app_id` values valid Steam application IDs?
- Are playtime values minutes or hours?
- Can the same `(user_id, app_id)` pair appear multiple times?
- How is recent playtime encoded?
- How many users have:
  - >= 2 owned games,
  - >= 5 played games,
  - >= 10 played games?
- What fraction of owned games have zero playtime?

## Output Tables

```text
data/interim/users.parquet
data/interim/games_source.parquet
data/interim/ownerships.parquet
data/interim/friendships.parquet
```

## Acceptance Criteria

- Schema validation succeeds.
- Duplicate rules are documented.
- Dataset statistics are reproducible.
- Unit tests cover malformed and valid sample inputs.
