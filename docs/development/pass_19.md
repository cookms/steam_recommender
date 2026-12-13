# Pass 19 — Retraining Pipeline

Status: **Planned**.

[Roadmap](../../DEVELOPMENT_PLAN.md) · [Current handoff](../../HANDOFF.md)

## Pass specification and acceptance

## Goal

Build a reproducible model-refresh workflow.

```text
new data
   ↓
validation
   ↓
feature build
   ↓
candidate training
   ↓
offline evaluation
   ↓
quality report
   ↓
registry
   ↓
manual promotion
```

Initially require manual promotion rather than automatic production replacement.
