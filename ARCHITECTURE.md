# Architecture

## Current implemented system

The package uses a `src/` layout. YAML controls data paths, split parameters, model definitions, and artifact paths. Scripts delegate to reusable modules; tests include synthetic relational fixtures and hand-computed metrics.

```mermaid
flowchart TD
    HF[Hugging Face pinned snapshot] --> DL[data.download / snapshot_download]
    DL --> RAW[Immutable raw CSVs + README + manifest]
    RAW --> PV[data.previews: streaming inspection samples]
    RAW --> AS[data.audit: audited_ownership_source]
    AS --> AUD[Aggregate audit + notebook figures]
    AS --> SPLIT[data.split: deterministic engaged holdouts]
    SPLIT --> TRAIN[train.parquet]
    SPLIT --> LABELS[validation/test parquet]
    SPLIT --> CAT[Training-supported catalog + split manifest]
    TRAIN --> POP[models.popularity: training-only aggregate scores]
    CAT --> POP
    TRAIN --> CF[models.item_similarity: sparse cosine neighbors]
    CAT --> CF
    CF --> EV
    POP --> EV[evaluation.evaluator]
    LABELS --> EV
    TRAIN --> EV
    CAT --> EV
    EV --> MET[Aggregate ranking / coverage reports]
```

| Layer | Implemented components | Responsibility |
| --- | --- | --- |
| Source preparation | `data/download.py`, `data/previews.py` | Pinned download, source hashes, immutable paths, bounded-memory previews |
| Source contract/audit | `data/audit.py`, `data/audit_plots.py` | Shared typed temporary relation, exact duplicate/conflict rules, aggregate diagnostics |
| Provisional canonical ingestion | `data/schemas.py`, `data/ingest_ownership.py` | Synthetic CSV contract; not yet reconciled into the four real Pass 1 source tables |
| Split preparation | `data/split.py` | Engaged-only deterministic holdouts, ownership preservation, training-only item support |
| Ranking evaluation | `evaluation/metrics.py`, `evaluator.py`, `benchmark.py` | Macro metrics, candidate exclusions, frozen stages, dummy comparison and artifact verification |
| Popularity benchmark | `models/popularity.py`, `evaluation/popularity_benchmark.py` | Four training-only definitions, validation selection, persistence, full-source comparisons |
| Item-item benchmark | `models/item_similarity.py`, `evaluation/item_similarity_benchmark.py` | Three training-only signals, block cosine/top-neighbor graph, validation selection, private history artifact and popularity comparison |
| Utilities | `utils/config.py`, `paths.py`, `logging.py` | Configuration, repository paths and logging |

## Contracts and artifact boundaries

- Source dataset: `steamgamerecommender/data_files_public`, revision `d31fadbdcea69f26d3a3a6515607be1a23293303`; four partitions contain original `users.csv`, `games.csv`, `users_games.csv`, `friends.csv`.
- Raw data and generated previews stay ignored. User IDs are anonymized; review-author joins are unsupported.
- `audited_ownership_source()` yields an ephemeral DuckDB relation with `uid`, `app_id`, lifetime/recent minute values, provenance and quality counts. Memory is bounded and scratch spill files live under ignored `data/interim/`.
- Evaluation artifacts under ignored `data/processed/evaluation/` are `train.parquet`, `validation.parquet`, `test.parquet`, `training_catalog.parquet`, and `split_manifest.json`.
- Evaluation interaction schema: `user_id` string, `app_id` int64, lifetime float64 minutes, nullable recent float64 minutes. The catalog stores app ID and training-engaged-user support.
- Models consume training artifacts only; labels go to evaluation. A shared frozen catalog/history is used for validation and test. Selected popularity and item-item models are persisted under ignored `artifacts/models/`. The item-item NPZ includes private user histories and must never be tracked or published; aggregate reports contain no user-level outputs.
- Machine-readable aggregate reports under `reports/` are reviewable; generated model/required metrics copies under `artifacts/` are ignored.
- Detailed semantics and metric conventions are maintained in [interaction policy](docs/interaction_policy.md), [evaluation protocol](docs/evaluation_protocol.md), and [popularity baseline](docs/popularity_baseline.md).

## Outstanding source-table boundary

Pass 1's real `users.parquet`, `games_source.parquet`, `ownerships.parquet`, and `friendships.parquet` are not complete. The working audited relation and evaluation artifacts above are explicit interfaces, not evidence that those separate outputs exist. Keep this distinction when integrating future pipelines.

## Planned architecture (not implemented)

Metadata/reviews will enrich normalized dimensions/facts; collaborative and content retrieval will feed hybrid ranking. Later passes add API serving, justified persistence/cache, deployment, experiment tracking, monitoring and retraining. No ALS, metadata/review collection, hybrid ranking, API or production infrastructure is currently implemented. See [the roadmap](DEVELOPMENT_PLAN.md) for sequencing and acceptance.

The original detailed normalized model, proposed repository tree, and target system diagram follow as future design references. Their filenames/components are aspirational and must not be mistaken for the implemented tree above.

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
