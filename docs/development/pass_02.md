# Pass 02 — Data Audit & Interaction Semantics

Status: **Complete**.

[Roadmap](../../DEVELOPMENT_PLAN.md) · [Current handoff](../../HANDOFF.md)

## Implementation record

The full-source audit is implemented, with an executed [notebook](../../notebooks/01_data_audit.ipynb), [aggregate report](../../reports/data_audit/audit_summary.json), and [interaction policy](../interaction_policy.md). It audits 24,178,672 accepted pairs after exact duplicate collapse/conflict exclusion. Unplayed ownership is 46.12%. All seven distributions, A–E formula comparisons, and required user/item threshold analyses are recorded. Historical validation: 63 tests and Ruff passed. No permanent coefficients were selected.

## Pass specification and acceptance

## Goal

Define the initial implicit-feedback problem using evidence from the dataset.

## Notebook

```text
notebooks/01_data_audit.ipynb
```

## Required Analyses

### User activity

Plot distributions of:

- owned games per user,
- played games per user,
- total playtime per user,
- recent playtime per user.

### Item activity

Plot distributions of:

- owners per game,
- players per game,
- total playtime per game.

### Ownership vs engagement

Quantify:

```text
owned + never played
owned + low playtime
owned + moderate playtime
owned + high playtime
recently played
```

## Initial Candidate Interaction Definitions

Evaluate several possible implicit preference functions.

### A. Ownership only

```python
strength = 1.0
```

### B. Binary played

```python
strength = 1.0 if playtime_forever > 0 else 0.0
```

### C. Log playtime

```python
strength = log1p(playtime_forever)
```

### D. Ownership + playtime

```python
strength = alpha + beta * log1p(playtime_forever)
```

### E. Lifetime + recent activity

```python
strength = (
    alpha
    + beta * log1p(playtime_forever)
    + gamma * log1p(playtime_recent)
)
```

Do not permanently choose coefficients in this pass.

## Filtering Analysis

Compare possible user minimums:

```text
>= 3 positive/engaged games
>= 5
>= 10
```

Compare possible item minimums:

```text
>= 5 users
>= 10
>= 25
>= 50
```

Report how much data survives each threshold.

## Deliverable

Create a documented recommendation policy in:

```text
docs/interaction_policy.md
```

## Acceptance Criteria

The initial definition of:

- positive interaction,
- weak interaction,
- candidate user,
- candidate item,
- excluded interaction,

is explicit and evidence-based.
