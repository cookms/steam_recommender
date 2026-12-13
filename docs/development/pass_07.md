# Pass 07 — Steam Game Metadata Enrichment

Status: **Planned**.

[Roadmap](../../DEVELOPMENT_PLAN.md) · [Current handoff](../../HANDOFF.md)

## Pass specification and acceptance

## Goal

Build a robust metadata ingestion pipeline.

## Tasks

Create:

```text
steam_client.py
fetch_games.py
normalize_games.py
```

Support:

- retries,
- backoff,
- checkpointing,
- local caching,
- resumable collection,
- malformed response handling.

## Canonical Item Metadata

Store in:

```text
data/interim/steam_games.parquet
```

## Leakage Classification

Each field should be labeled as:

```text
static_or_slow
time_varying
unknown
```

Example:

```text
release_date          static
developer             static
genres                static-ish
description           static-ish
current_price         time-varying
current_review_count  time-varying
current_review_score  time-varying
```

## Acceptance Criteria

A sampled set of known `app_id` values can be fetched, normalized, cached, and reloaded reproducibly.
