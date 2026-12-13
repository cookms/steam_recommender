# Pass 08 — Content-Based Recommender

Status: **Planned**.

[Roadmap](../../DEVELOPMENT_PLAN.md) · [Current handoff](../../HANDOFF.md)

## Pass specification and acceptance

## Goal

Use item metadata for recommendation and cold-start support.

## V1 Representation

Start simple:

```text
genres
tags
description
```

using:

```text
TF-IDF
+
cosine similarity
```

## Later Representation

Optionally replace or augment with:

```text
sentence embeddings
```

## Evaluation

Compare:

```text
popularity
item-item CF
ALS
content-only
```

Also evaluate new / low-interaction items separately.

## Acceptance Criteria

A user can receive recommendations based only on a small set of liked games.
