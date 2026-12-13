# Pass 14 — FastAPI Serving

Status: **Planned**.

[Roadmap](../../DEVELOPMENT_PLAN.md) · [Current handoff](../../HANDOFF.md)

## Pass specification and acceptance

## Goal

Expose the recommender as a service.

Initial routes:

```http
GET /health
GET /users/{user_id}/recommendations?k=10
GET /games/{app_id}/similar?k=10
POST /recommendations/preferences
```

Example cold-start request:

```json
{
  "liked_games": [
    1145360,
    367520,
    588650
  ]
}
```

## Requirements

- Pydantic request/response models.
- Model version in responses.
- graceful unknown-user handling.
- graceful unknown-game handling.
- deterministic testing.
