# Pass 15 — Persistence & Caching

Status: **Planned**.

[Roadmap](../../DEVELOPMENT_PLAN.md) · [Current handoff](../../HANDOFF.md)

## Pass specification and acceptance

## Goal

Introduce production-minded storage only after API serving works.

Suggested components:

```text
PostgreSQL
```

for:

```text
game metadata
users
interaction snapshots
```

and later:

```text
Redis
```

for:

```text
popular recommendations
precomputed user recommendations
similar-game queries
```

Do not add Redis until cacheable API workloads exist.
