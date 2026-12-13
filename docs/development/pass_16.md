# Pass 16 — Docker

Status: **Planned**.

[Roadmap](../../DEVELOPMENT_PLAN.md) · [Current handoff](../../HANDOFF.md)

## Pass specification and acceptance

## Goal

Containerize serving.

Suggested services:

```text
docker-compose
│
├── recommender-api
├── postgres
└── redis     # optional until needed
```

Acceptance:

```text
docker compose up
```

should start a usable local recommendation API.
