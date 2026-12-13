# Steam Recommendation System — Development Plan & Architecture

## 1. Project Goal

Build a production-oriented Steam game recommendation system that combines:

- user library / ownership history,
- lifetime and recent playtime,
- Steam game metadata,
- Steam review data,
- optional social/friendship signals,
- collaborative filtering,
- content-based recommendation,
- hybrid ranking,
- production API serving,
- reproducible evaluation,
- experiment tracking,
- monitoring and retraining.

The project should be built incrementally. Each development pass should leave the repository in a working, testable state and should avoid implementing future phases prematurely.

The intended portfolio story is:

> Design, evaluate, deploy, and monitor a multi-signal recommendation system using real Steam behavior and metadata.

---

# 2. Core Recommendation Problem

Primary task:

> Given a Steam user's observed game library and engagement history, rank unseen games by how likely the user is to engage with or enjoy them.

Initial interaction signals:

- game ownership,
- lifetime playtime,
- recent playtime.

Later interaction signals:

- explicit positive/negative reviews,
- review timestamps,
- review-time playtime,
- review text,
- social/friendship features.

The project should treat this as a **ranking / retrieval problem**, not primarily as a regression or binary classification problem.

Primary ranking metrics should eventually include:

- Recall@K,
- Precision@K,
- NDCG@K,
- MAP@K,
- HitRate@K.

Secondary system-level metrics should eventually include:

- catalog coverage,
- popularity bias,
- novelty,
- diversity,
- cold-start performance.

---

# 3. Primary Data Sources

## 3.1 Ownership / Play-History Dataset

Use the Steam ownership / friendship dataset discussed during planning as the behavioral backbone.

Expected logical tables:

### users

```text
user_id
...
```

### ownerships

```text
user_id
app_id
playtime_forever
playtime_recent
...
```

### games

```text
app_id
name
genres
tags
description
price
review aggregates
...
```

### friendships

```text
user_id
friend_user_id
```

Do not assume that all supplied fields are trustworthy or consistently typed. Build explicit ingestion and schema validation.

---

## 3.2 Steam Game Metadata

Enrich the item catalog using Steam-accessible metadata keyed by `app_id`.

Possible metadata fields:

```text
app_id
name
release_date
developers
publishers
genres
categories
tags
short_description
about_the_game
price
windows
linux
mac
controller_support
required_age
```

Metadata should be normalized into a canonical item table.

Potentially time-varying fields such as current price, current review count, and current review score should be marked separately from relatively static metadata.

---

## 3.3 Steam Reviews

Steam reviews should be ingested separately and joined by:

```text
app_id
```

and, only if validated:

```text
steam_user_id
```

Potential review fields:

```text
recommendation_id
app_id
steam_user_id
timestamp_created
timestamp_updated
voted_up
review_text
playtime_forever
playtime_at_review
playtime_last_two_weeks
last_played
votes_up
weighted_vote_score
steam_purchase
received_for_free
```

A user-level join between ownership history and reviews must **not** be assumed until the ownership dataset's user identifier is verified to be compatible with Steam's review-author SteamID.

---

# 4. Key Data Modeling Principle

Do **not** collapse all raw data into one giant dataframe.

Use normalized source tables and create derived ML tables.

Recommended logical model:

```text
dim_users
---------
user_id PK

dim_games
---------
app_id PK
metadata...

fact_ownership
--------------
user_id
app_id
playtime_forever
playtime_recent

fact_reviews
------------
recommendation_id PK
user_id
app_id
timestamp_created
voted_up
review_text
playtime_at_review
...

fact_friendships
----------------
user_id
friend_user_id
```

Derived ML tables:

```text
interaction_features
game_features
user_features
candidate_features
training_examples
evaluation_sets
```

---

# 5. Repository Architecture

Recommended repository structure:

```text
steam-recommender/
│
├── README.md
├── pyproject.toml
├── .gitignore
├── .env.example
├── Makefile
├── Dockerfile
├── docker-compose.yml
│
├── configs/
│   ├── data.yaml
│   ├── model.yaml
│   ├── evaluation.yaml
│   └── serving.yaml
│
├── data/
│   ├── raw/                  # gitignored
│   │   ├── ownership/
│   │   └── steam_api/
│   │       ├── games/
│   │       └── reviews/
│   ├── interim/
│   ├── processed/
│   └── sample/               # small tracked test fixture data
│
├── notebooks/
│   ├── 01_data_audit.ipynb
│   ├── 02_interaction_eda.ipynb
│   ├── 03_baselines.ipynb
│   ├── 04_collaborative_filtering.ipynb
│   ├── 05_content_model.ipynb
│   ├── 06_hybrid_model.ipynb
│   └── 07_error_analysis.ipynb
│
├── src/
│   └── steam_recommender/
│       ├── __init__.py
│       │
│       ├── data/
│       │   ├── schemas.py
│       │   ├── ingest_ownership.py
│       │   ├── steam_client.py
│       │   ├── fetch_games.py
│       │   ├── fetch_reviews.py
│       │   ├── normalize_games.py
│       │   ├── normalize_reviews.py
│       │   ├── clean.py
│       │   └── split.py
│       │
│       ├── features/
│       │   ├── interaction_features.py
│       │   ├── user_features.py
│       │   ├── game_features.py
│       │   ├── review_features.py
│       │   ├── social_features.py
│       │   └── text_embeddings.py
│       │
│       ├── models/
│       │   ├── popularity.py
│       │   ├── item_similarity.py
│       │   ├── als.py
│       │   ├── content_based.py
│       │   ├── hybrid.py
│       │   ├── ranker.py
│       │   └── registry.py
│       │
│       ├── evaluation/
│       │   ├── metrics.py
│       │   ├── evaluator.py
│       │   ├── diagnostics.py
│       │   └── cold_start.py
│       │
│       ├── serving/
│       │   ├── recommender.py
│       │   ├── schemas.py
│       │   └── cache.py
│       │
│       ├── pipelines/
│       │   ├── build_dataset.py
│       │   ├── train.py
│       │   ├── evaluate.py
│       │   ├── build_features.py
│       │   └── generate_candidates.py
│       │
│       └── utils/
│           ├── logging.py
│           ├── paths.py
│           └── io.py
│
├── api/
│   ├── main.py
│   └── routes/
│       ├── health.py
│       ├── recommendations.py
│       └── games.py
│
├── scripts/
│   ├── download_data.py
│   ├── fetch_metadata.py
│   ├── fetch_reviews.py
│   ├── train_model.py
│   └── benchmark_models.py
│
├── tests/
│   ├── test_schemas.py
│   ├── test_ingestion.py
│   ├── test_features.py
│   ├── test_metrics.py
│   ├── test_models.py
│   └── test_api.py
│
├── artifacts/
│   ├── models/
│   ├── mappings/
│   └── metrics/
│
├── reports/
│   ├── figures/
│   └── model_card.md
│
└── .github/
    └── workflows/
        ├── tests.yml
        └── docker.yml
```

---

# 6. High-Level System Architecture

```text
                  ┌────────────────────────────┐
                  │ Ownership / Play Dataset   │
                  └─────────────┬──────────────┘
                                │
                                ▼
                      ┌─────────────────┐
                      │ Data Validation │
                      │ + Normalization │
                      └────────┬────────┘
                               │
            ┌──────────────────┼──────────────────┐
            │                  │                  │
            ▼                  ▼                  ▼
       dim_users          fact_ownership      friendships
                                                    │
                                                    │
Steam Metadata API                                 │
      │                                             │
      ▼                                             │
   dim_games                                        │
      │                                             │
Steam Review API                                    │
      │                                             │
      ▼                                             │
 fact_reviews                                       │
      │                                             │
      └───────────────────┬─────────────────────────┘
                          ▼
                 Feature Engineering
                          │
             ┌────────────┼────────────┐
             │            │            │
             ▼            ▼            ▼
         user feats    item feats  interaction feats
             │            │            │
             └────────────┼────────────┘
                          ▼
                  Candidate Generation
                          │
             ┌────────────┴────────────┐
             ▼                         ▼
     Collaborative Filtering     Content Retrieval
             │                         │
             └────────────┬────────────┘
                          ▼
                     Hybrid Ranker
                          │
                          ▼
                   Top-K Recommendations
                          │
                          ▼
                      FastAPI
                          │
               ┌──────────┴──────────┐
               ▼                     ▼
            Cache                PostgreSQL
```

---

# 7. Development Strategy

The system should be implemented in small passes.

Rules for every pass:

1. Keep the repository runnable.
2. Add or update tests for new behavior.
3. Avoid implementing future-phase infrastructure unless needed now.
4. Prefer simple, interpretable baselines before complex models.
5. Record architectural decisions in documentation.
6. Keep notebooks focused on analysis; reusable logic belongs in `src/`.
7. Save model/evaluation outputs in reproducible machine-readable formats.
8. Do not commit large raw data files.
9. Do not introduce Spark, Kubernetes, Feast, Kafka, or similar infrastructure unless a demonstrated scalability problem justifies it.
10. Every modeling improvement must be compared against an existing baseline under the same evaluation protocol.

---

# 8. Development Pass 0 — Repository Bootstrap

**Status: COMPLETE (2026-09-26).** See `HANDOFF.md` and the Pass 0 implementation handoff appended to this document.

## Goal

Create a clean, installable, testable Python project.

## Tasks

- Create repository structure.
- Add `pyproject.toml`.
- Add development dependencies:
  - pandas,
  - numpy,
  - scipy,
  - scikit-learn,
  - pyarrow,
  - pydantic,
  - pytest,
  - ruff,
  - jupyter,
  - matplotlib.
- Add `.gitignore`.
- Add `.env.example`.
- Add basic logging utilities.
- Add path utilities.
- Add configuration loading.
- Add a minimal README.
- Add one trivial unit test.
- Add GitHub Actions for lint + tests.

## Acceptance Criteria

```text
pip install -e .
pytest
ruff check .
```

all succeed.

## Do Not Build Yet

- recommender models,
- FastAPI,
- Steam API ingestion,
- MLflow,
- Redis,
- Docker orchestration.

---

# 9. Development Pass 1 — Ownership Dataset Ingestion

**Status: IMPLEMENTED against synthetic fixtures (2026-12-06); raw source downloads
and streaming previews complete; canonical source audit/acceptance pending.**
See `docs/ownership_source_audit.md` for observed source preparation findings.
See `docs/ownership_ingestion.md`
for the exact supported contract, reproducible statistics, validation/duplicate
rules, and outstanding source questions. See `HANDOFF.md` for implementation status.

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

---

# 10. Development Pass 2 — Data Audit & Interaction Semantics

**Status: COMPLETE (2026-12-06).** The executed `notebooks/01_data_audit.ipynb`,
`reports/data_audit/audit_summary.json`, and `docs/interaction_policy.md` contain
the full-source findings, explicit quality rules, A–E candidate comparisons,
and all required filtering analyses. The audit reads verified source CSVs directly;
the separate Pass 1 real-data canonical parquet deliverables remain outstanding.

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

---

# 11. Development Pass 3 — Evaluation Framework

**Status: COMPLETE (2026-12-06).** See `docs/evaluation_protocol.md`,
`scripts/evaluate_dummy.py`, and the aggregate JSON/CSV benchmark under
`reports/evaluation/`. Full-source deterministic holdouts and training-only
candidate support are implemented; all five metrics have hand-computed tests.
The shared audited-source interface avoids assuming the separate Pass 1
canonical parquet deliverables already exist.

## Goal

Build the evaluation framework **before** serious model development.

## Primary Split

Because the ownership dataset is a snapshot, use a per-user held-out ranking split.

Example:

```text
user library:
A B C D E F

train:
A B C D

validation:
E

test:
F
```

Initially use deterministic seeded random holdout per user unless interaction timestamps become available.

## Important Constraint

Owned-but-unplayed games should not automatically be treated as true negatives.

Create separate notions of:

```text
observed_owned
observed_engaged
held_out_positive
unobserved_candidate
```

## Metrics

Implement:

```text
Precision@K
Recall@K
HitRate@K
NDCG@K
MAP@K
```

Add later:

```text
coverage
novelty
diversity
popularity bias
```

## Baseline Candidate Rules

Recommendations should:

- exclude training interactions,
- exclude already-owned games for deployment-style recommendation,
- optionally evaluate "predict held-out library item" separately from "recommend new-to-user game".

Document this distinction carefully.

## Tests

Metric functions must have hand-computed test cases.

## Acceptance Criteria

A dummy recommender can be evaluated end-to-end and produce a saved metrics JSON/CSV artifact.

---

# 12. Development Pass 4 — Popularity Baseline

**Status: COMPLETE (2026-12-12).** Four training-only popularity definitions,
deterministic ties/exclusions, validation-based selection, persisted model,
ranking/coverage metrics, unit tests, and a full-source benchmark are implemented.
See `docs/popularity_baseline.md`, `scripts/benchmark_models.py`, and
`artifacts/metrics/popularity.json` (aggregate tracked copies under `reports/evaluation/`).

## Goal

Establish the first benchmark.

## Model

Recommend globally popular games using one or more definitions:

```text
owner count
player count
total playtime
recent playtime
```

## Evaluate

Report:

```text
Recall@10
NDCG@10
HitRate@10
coverage
```

## Deliverables

```text
src/steam_recommender/models/popularity.py
artifacts/metrics/popularity.json
```

## Acceptance Criteria

- deterministic output,
- unit tests,
- end-to-end benchmark script,
- results documented.

---

# 13. Development Pass 5 — Item-Item Collaborative Filtering

## Goal

Add a simple personalized collaborative baseline.

Possible similarity inputs:

- binary ownership,
- binary played,
- weighted playtime.

Implement cosine-based item similarity.

For a user's history:

```text
liked/engaged games
        ↓
nearest items
        ↓
aggregate similarity
        ↓
top-K unseen items
```

## Compare

```text
popularity
vs
item-item ownership CF
vs
item-item playtime-weighted CF
```

## Acceptance Criteria

Personalized recommendations outperform or meaningfully differ from popularity under the same evaluation framework.

---

# 14. Development Pass 6 — Implicit ALS

## Goal

Implement the first serious collaborative-filtering model.

Use an implicit-feedback matrix:

```text
users × games
```

Test interaction confidence definitions:

```text
ownership
binary played
log playtime
ownership + log playtime
lifetime + recent playtime
```

Tune a small set of:

```text
factors
regularization
iterations
confidence scaling
```

## Experiment Tracking

At minimum save:

```text
run_id
model
parameters
data version
Recall@K
NDCG@K
coverage
training time
```

MLflow may be introduced here if useful, but plain structured experiment files are acceptable first.

## Acceptance Criteria

- reproducible training,
- serialized model,
- benchmark table,
- documented best configuration.

---

# 15. Development Pass 7 — Steam Game Metadata Enrichment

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

---

# 16. Development Pass 8 — Content-Based Recommender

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

---

# 17. Development Pass 9 — Steam Review Ingestion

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

---

# 18. Development Pass 10 — Review-Aware Features

## Goal

Use explicit feedback without contaminating the core evaluation design.

Potential item-level features:

```text
positive_fraction
review_count
median_playtime_at_review
positive_playtime_median
negative_playtime_median
recent_review_rate
```

Potential user-level signals, if identity join is valid:

```text
positive_review_history
negative_review_history
reviewed_genre_affinity
reviewed_developer_affinity
```

Potential interaction label:

```text
review_preference ∈ {-1, 0, +1}
```

## Key Experiment

Compare:

```text
M1 ownership
M2 ownership + playtime
M3 ownership + playtime + review preference
```

under the same evaluation protocol.

---

# 19. Development Pass 11 — Hybrid Recommendation

## Goal

Combine collaborative and content signals.

Initial score:

```text
hybrid_score =
    alpha * collaborative_score
    + beta * content_score
    + gamma * popularity_score
```

Tune weights on validation data.

## Cold Start

Explicitly support:

### New user

Use:

```text
popular games
+
preference onboarding
```

### New item

Use:

```text
metadata/content similarity
```

### Sparse user

Blend:

```text
content
+
popularity
+
CF
```

based on interaction count.

## Acceptance Criteria

Hybrid evaluation results are compared against ALS and content-only baselines.

---

# 20. Development Pass 12 — Two-Stage Recommender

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

---

# 21. Development Pass 13 — Social Recommendation

## Goal

Evaluate whether Steam friendship information improves recommendations.

Possible features:

```text
friends_owned_count
friends_owned_fraction
friends_played_count
friends_recently_played_fraction
friend_weighted_playtime
```

Do not use social data until all simpler baselines are stable.

## Research Question

> Does social information improve ranking quality beyond collaborative and content signals?

---

# 22. Development Pass 14 — FastAPI Serving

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

---

# 23. Development Pass 15 — Persistence & Caching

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

---

# 24. Development Pass 16 — Docker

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

---

# 25. Development Pass 17 — Experiment Tracking / Model Registry

## Goal

Make experiments reproducible and comparable.

Possible tool:

```text
MLflow
```

Track:

```text
dataset version
git commit
model type
hyperparameters
evaluation metrics
training time
artifact path
```

Do not deploy automatically based on one metric.

---

# 26. Development Pass 18 — Monitoring

## Goal

Add lightweight production observability.

Track:

```text
request count
latency
errors
unknown users
unknown games
recommendation coverage
average popularity
model version
```

Later monitor:

```text
catalog drift
interaction drift
genre distribution drift
engagement drift
```

---

# 27. Development Pass 19 — Retraining Pipeline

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

---

# 28. Interaction Semantics — Working Specification

Until data audit proves otherwise:

## Observed Ownership

```python
owned = 1
```

means the game exists in the user's library.

It does **not** automatically mean the user likes the game.

## Engagement

```python
engaged = playtime_forever > 0
```

is stronger evidence than ownership alone.

## Strong Engagement

Do not hard-code a universal threshold initially.

Investigate:

```text
1 hour
5 hours
10 hours
genre-relative thresholds
percentile-based thresholds
```

## Recent Interest

```text
playtime_recent > 0
```

may indicate current preference but should be treated as a separate feature.

## Explicit Review Preference

If available:

```text
positive review = +1
negative review = -1
no review       = 0 / unknown
```

Do not interpret no review as neutral or negative.

---

# 29. Filtering Rules — Working Specification

Final thresholds must come from the data audit.

Initial values to evaluate:

## Users

```text
min engaged items:
3
5
10
```

Likely initial production experiment:

```text
>= 5 engaged games
```

## Items

Evaluate:

```text
>= 5 users
>= 10 users
>= 25 users
>= 50 users
```

Avoid filtering the long tail too aggressively because cold-start and coverage matter.

---

# 30. Split Strategy — Working Specification

## Primary Evaluation

Because ownership data is likely snapshot-based:

```text
per-user held-out interactions
```

Use validation and test items per eligible user.

Example:

```text
>= 5 engaged items

train       N - 2
validation  1
test        1
```

Use fixed random seeds.

## Secondary Evaluation

If review timestamps or reliable event timestamps can be joined:

```text
temporal evaluation
```

Create a separate timestamped-review benchmark.

Never pretend snapshot ownership data has chronological ordering when it does not.

---

# 31. Data Leakage Rules

Avoid using information unavailable at recommendation time.

Potential leakage fields include:

```text
current review count
current review score
current popularity
current price
future interaction totals
future friend activity
```

Static metadata is generally safer:

```text
release date
developer
publisher
genres
categories
description
platform support
```

Every feature family should document its temporal assumptions.

---

# 32. Model Benchmark Ladder

Models should be added in this order unless a specific reason justifies otherwise:

```text
0. Random sanity baseline
1. Popularity baseline
2. Item-item collaborative filtering
3. Implicit ALS
4. Content-based recommender
5. Hybrid recommender
6. Review-aware recommender
7. Two-stage retrieval + ranking
8. Social recommender
```

Every model must be compared against earlier baselines.

---

# 33. Production API Contract — Initial Draft

## Health

```http
GET /health
```

Response:

```json
{
  "status": "ok",
  "model_version": "als_v1"
}
```

## User Recommendations

```http
GET /users/{user_id}/recommendations?k=10
```

## Similar Games

```http
GET /games/{app_id}/similar?k=10
```

## Cold-Start Preferences

```http
POST /recommendations/preferences
```

Request:

```json
{
  "liked_games": [1145360, 367520]
}
```

---

# 34. Testing Strategy

## Unit Tests

Cover:

```text
schema normalization
data validation
deduplication
interaction weighting
split logic
metric calculations
candidate exclusion
model save/load
API schemas
```

## Integration Tests

Cover:

```text
sample raw data
→ ingestion
→ feature build
→ model train
→ evaluation
→ recommendation
```

## Regression Tests

Preserve known results on the small sample dataset so refactors do not silently change behavior.

---

# 35. Configuration Philosophy

Avoid hard-coding experiment settings.

Example:

```yaml
data:
  min_user_interactions: 5
  min_item_interactions: 10

interaction:
  mode: log_playtime
  recent_weight: 0.0

split:
  strategy: per_user_holdout
  validation_items: 1
  test_items: 1
  random_state: 42

evaluation:
  k_values: [5, 10, 20]

model:
  type: als
  factors: 64
  regularization: 0.05
  iterations: 20
```

---

# 36. Notebook Philosophy

Notebooks should communicate reasoning.

Reusable code belongs in `src/`.

Notebook responsibilities:

```text
01_data_audit
    understand raw data

02_interaction_eda
    justify interaction semantics

03_baselines
    explain baseline behavior

04_collaborative_filtering
    compare CF experiments

05_content_model
    investigate metadata

06_hybrid_model
    compare combination strategies

07_error_analysis
    analyze success/failure cases
```

No production logic should exist only inside notebooks.

---

# 37. README End-State

The final README should eventually include:

```text
# Steam Game Recommendation System

## Problem

## Demo

## Architecture

## Data Sources

## Interaction Semantics

## Evaluation Strategy

## Models

## Results

## Cold-Start Strategy

## API

## Reproducibility

## Testing

## Deployment

## Monitoring

## Limitations

## Future Work
```

---

# 38. Portfolio-Focused Deliverables

By project completion, a reviewer should be able to see evidence of:

### Data engineering

- API ingestion,
- schema validation,
- normalized data model,
- parquet-based processing,
- checkpointed collection.

### Data science

- EDA,
- interaction semantics,
- filtering decisions,
- rigorous offline evaluation,
- baseline comparisons,
- error analysis.

### Machine learning

- collaborative filtering,
- implicit feedback,
- content representation,
- hybrid recommendation,
- ranking.

### Software engineering

- package structure,
- testing,
- typed schemas,
- CI,
- configuration management.

### Production ML

- API serving,
- serialization,
- Docker,
- experiment tracking,
- monitoring,
- retraining workflow.

---

# 39. Agent Instructions for Future Development Passes

When another development agent receives this document:

1. Read the full file before editing.
2. Identify the earliest incomplete development pass.
3. Work only on that pass unless dependencies require a small adjacent change.
4. Inspect existing code before creating duplicate utilities.
5. Preserve existing interfaces when possible.
6. Add tests for new behavior.
7. Run the relevant test suite.
8. Update documentation if assumptions change.
9. Do not silently change interaction semantics.
10. Do not silently change evaluation splits.
11. Record unresolved questions in the handoff section.
12. Do not add large dependencies without justification.
13. Do not commit raw datasets or secrets.
14. Keep all API credentials in environment variables.
15. Prefer clear, simple implementations before optimization.

---

# 40. Required Handoff Template After Each Pass

Every development pass should end with an update to a handoff file such as:

```text
HANDOFF.md
```

Use the following structure:

```markdown
# Current Status

## Completed Pass

Pass X — Name

## Implemented

- item
- item
- item

## Files Added

- path
- path

## Files Modified

- path
- path

## Tests

- command
- result

## Important Decisions

- decision
- rationale

## Assumptions

- assumption

## Known Issues

- issue

## Open Questions

- question

## Recommended Next Pass

Pass X+1 — Name

## Suggested First Task

Concrete next action.
```

---

# 41. First Agent Assignment

The first implementation agent should begin with:

```text
Development Pass 0 — Repository Bootstrap
```

If the repository already exists and contains a valid installable Python package, inspect it first and adapt rather than replacing it.

After Pass 0 succeeds, continue with:

```text
Development Pass 1 — Ownership Dataset Ingestion
```

Do **not** begin recommender modeling before the ingestion, data audit, and evaluation framework are in place.

---

# 42. Guiding Principle

The project should evolve from:

```text
clean data
    ↓
trustworthy evaluation
    ↓
simple baseline
    ↓
better models
    ↓
hybrid recommendation
    ↓
production serving
    ↓
monitoring and retraining
```

The portfolio value comes not from using the most complex model, but from demonstrating that each layer of the recommendation system is justified, reproducible, evaluated, and production-aware.


---

# 43. Implementation Handoff — Pass 0

## Current Status

The repository bootstrap is implemented. Development should proceed to Pass 1 only after cloning/copying this scaffold into the working Git repository and running the acceptance checks in a normal network-enabled development environment.

## Completed Pass

**Pass 0 — Repository Bootstrap**

## Implemented

- Created a `src/`-layout Python package named `steam_recommender`.
- Added `pyproject.toml` with runtime and development dependencies.
- Added YAML configuration files for data, model, evaluation, and future serving settings.
- Added reusable project-root/path utilities.
- Added reusable logging configuration utilities.
- Added a safe YAML configuration loader that requires a mapping at the top level.
- Added `.gitignore` rules to keep raw/interim/processed data, generated artifacts, environments, caches, and secrets out of Git while preserving tracked fixture directories.
- Added `.env.example` with placeholders only; no credentials are stored.
- Added a minimal project README and Makefile.
- Added a bootstrap unit test.
- Added GitHub Actions CI that installs development dependencies, runs Ruff, and runs Pytest.
- Created the planned top-level data, notebook, artifact, report, config, source, test, and CI directories needed for the current pass.
- Deliberately did **not** implement recommendation models, FastAPI, Steam ingestion, MLflow, Redis, or Docker orchestration.

## Files Added

- `pyproject.toml`
- `.gitignore`
- `.env.example`
- `README.md`
- `Makefile`
- `configs/data.yaml`
- `configs/model.yaml`
- `configs/evaluation.yaml`
- `configs/serving.yaml`
- `src/steam_recommender/__init__.py`
- `src/steam_recommender/utils/__init__.py`
- `src/steam_recommender/utils/config.py`
- `src/steam_recommender/utils/logging.py`
- `src/steam_recommender/utils/paths.py`
- `tests/test_bootstrap.py`
- `.github/workflows/tests.yml`
- placeholder `.gitkeep` files under local-data/artifact/report/notebook directories.
- `HANDOFF.md`

## Files Modified

- `STEAM_RECOMMENDER_DEVELOPMENT_PLAN.md` — marked Pass 0 complete and appended this implementation handoff.

## Tests

Executed in the available sandbox:

```text
python -m pip install -e . --no-build-isolation --no-deps
SUCCESS

pytest -q
1 passed

python -m compileall -q src tests
SUCCESS
```

The exact first-run command `pip install -e ".[dev]"` could not complete in this sandbox because the environment cannot reach PyPI to resolve build/development dependencies. A local no-network editable install succeeded.

`ruff check .` could not be executed because Ruff is not preinstalled in the sandbox. The repository and GitHub Actions workflow are configured to install Ruff from the `dev` extra and run `ruff check .` in a normal network-enabled environment.

## Important Decisions

- Use Python **3.11+** as the initial supported version. This provides modern typing/features without unnecessarily requiring the newest interpreter.
- Use a standard `src/` package layout to prevent accidental imports from the repository root and make packaging behavior closer to production.
- Use YAML for human-editable project configuration because the development plan already defines YAML-style settings.
- Add `PyYAML` as a small explicit runtime dependency because configuration loading is required in Pass 0 but the original dependency list did not name a YAML parser.
- Keep runtime dependencies separate from the `dev` extra; `pytest`, `ruff`, and `jupyter` are development tools rather than package runtime requirements.
- Preserve empty local-data and artifact directories with `.gitkeep` while ignoring their generated contents.
- Keep configuration files intentionally minimal; interaction semantics, filtering thresholds, split behavior, and model settings remain deferred to the passes that establish them empirically.

## Assumptions

- The project will be developed with Python 3.11 or newer.
- GitHub Actions runners will have outbound package-index access.
- Raw ownership data is not yet present and should not be invented during Pass 0.
- Steam credentials, when eventually required, will be supplied through environment variables and never committed.

## Known Issues

- Full dependency resolution and Ruff execution were not possible in the current offline sandbox. These should be the first local/CI verification steps after the scaffold is placed in the actual repository.
- `pyarrow` is declared but was not installed in this sandbox; it becomes operationally important in Pass 1 when canonical parquet files are written.

## Open Questions

- What exact ownership/play-history source files and formats will be used for Pass 1?
- Is the behavioral dataset's `user_id` a real SteamID or an anonymized identifier?
- What units and null/sentinel conventions are used for lifetime and recent playtime?
- Does the source include a separate friendship table/file, and how are duplicate edges represented?

## Recommended Next Pass

**Pass 1 — Ownership Dataset Ingestion**

## Suggested First Task

Place a small representative sample of every ownership/play-history source file under a local raw-data path, inspect each source schema without assuming identifier compatibility or playtime units, and write the first explicit source-schema audit before implementing normalization.
