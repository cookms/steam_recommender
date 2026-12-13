# Pass 12 — Two-Stage Recommender

Status: **Planned**.

[Roadmap](../../DEVELOPMENT_PLAN.md) · [Current handoff](../../HANDOFF.md)

## Pass specification and acceptance

## Goal

Move toward a production-style retrieval + ranking architecture.

## Candidate Generation

Retrieve approximately:

```text
100–500 games/user
```

from:

```text
ALS
content similarity
popular/trending
optional social retrieval
```

## Ranking Model

Potential first ranker:

```text
LightGBM
or
XGBoost
```

Potential features:

```text
als_score
item_similarity_score
content_similarity
genre_overlap
tag_overlap
developer_affinity
publisher_affinity
price
release_age
popularity
recent_popularity
user_playtime_profile
user_genre_profile
```

## Acceptance Criteria

Compare two-stage ranking against raw ALS Top-K.
