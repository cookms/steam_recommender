# Pass 04 — Popularity Baseline

Status: **Complete**.

[Roadmap](../../DEVELOPMENT_PLAN.md) · [Current handoff](../../HANDOFF.md)

## Implementation record

# Current Status

## Completed Pass

**Pass 4 — Popularity Baseline: COMPLETE (2026-12-12).**

Working branch: `dev-pass1`. Environment: `steam_recommender`.
Earlier uncommitted work is preserved; no commits were created.

## Implemented

- Training-only global popularity with four definitions: owner count, player count,
  lifetime minutes, and known recent minutes.
- Deterministic descending scores with ascending application-ID ties.
- Caller-supplied ownership exclusions, unknown-user fallback, and short/empty lists.
- Aggregate score serialization and load support.
- Full-source validation/test comparison against the Pass 3 dummy on the identical
  split, catalog, users, and candidate exclusions.
- Selection by validation NDCG@10 before evaluating test; no test-based selection or refit.
- Catalog coverage@K alongside all five existing ranking metrics.
- Required metrics/model artifacts and tracked aggregate JSON/CSV copies.
- Unit tests, end-to-end benchmark, documented results and reproduction commands.

## Files Added This Pass

- `src/steam_recommender/models/__init__.py`
- `src/steam_recommender/models/popularity.py`
- `src/steam_recommender/evaluation/popularity_benchmark.py`
- `scripts/benchmark_models.py`
- `tests/test_popularity.py`
- `docs/popularity_baseline.md`
- `reports/evaluation/popularity.json`
- `reports/evaluation/popularity.csv`

Generated and ignored:

- `artifacts/models/popularity.json` — selected player-count model.
- `artifacts/metrics/popularity.json` — required full metrics artifact.

## Files Modified This Pass

- `configs/model.yaml` — popularity modes, validation selection, artifact paths.
- `src/steam_recommender/evaluation/evaluator.py` — optional coverage reporting.
- `src/steam_recommender/evaluation/benchmark.py` — shared split-integrity verifier.
- `README.md`, `docs/evaluation_protocol.md`, `STEAM_RECOMMENDER_DEVELOPMENT_PLAN.md`,
  and `HANDOFF.md`.

## Tests

Executed using `C:/Users/mscoo/miniforge3/envs/steam_recommender/python.exe`:

- `-m pytest -q` — **96 passed**.
- `-m ruff check .` — passed.
- `scripts/benchmark_models.py` — all four popularity definitions and the dummy
  evaluated successfully against the complete saved source-backed split.
- Dummy metrics and split fingerprint exactly match Pass 3.
- Loaded the selected persisted model and re-evaluated both full-source stages;
  results exactly match the saved selected-mode report.
- Synthetic benchmark repetition produces identical results and model hashes.
- `git diff --check` — passed, aside from expected LF/CRLF notices.
- Artifact ignore checks passed; no raw data or split files changed.

Tests cover exact hand-counted scores, tie-breaking, row-order independence,
missing recent aggregates, ownership exclusions, unknown users, short/empty
inventories, save/load, invalid/duplicate training rows, exact coverage unions,
validation selection, hidden-playtime independence, and artifact tampering.
No new dependencies, network access, or environment installation was needed.

## Important Decisions

- All statistics come from `train.parquet` only. Held-out labels and full-source
  audit totals never contribute to scores.
- Owners include zero-playtime ownership; players require lifetime >0. Neither
  definition changes the positive label or creates explicit negative labels.
- Lifetime/recent scores sum minutes; recent sums include known observations only.
  Unknown recent aggregates use zero for ranking as a conservative lower bound,
  with unknown counts retained. The eligible training catalog has 267 unknown
  recent observations. Source zero/default ambiguity remains.
- All models use the same 27,201 training-supported items and 73,084 users per stage.
  The 21 validation and 23 test targets outside the inventory remain in denominators.
- Validation and test share the frozen training history and catalog. All training
  ownership, including unplayed games, is excluded. Deployment callers instead
  supply the complete known library.
- Default selection: highest validation NDCG@10, ties resolved by configured mode order.
  Test comparisons are descriptive; they do not change selection.
- Coverage@K is distinct items recommended across users / fixed eligible catalog.
  It is a global union statistic, not a macro user average. No users => null;
  an empty catalog with users => zero.
- Optional coverage preserves Pass 3's original evaluator result schema by default.
- Only aggregate reports are tracked. Model and required metrics artifacts remain ignored.

## Full-Source Results

Snapshot: `d31fadbdcea69f26d3a3a6515607be1a23293303`.
Selected mode: **player_count**, using validation NDCG@10 = 0.120716.

| Mode | Validation Recall@10 | Validation NDCG@10 | Test Recall@10 | Test NDCG@10 | Test HitRate@10 | Coverage@10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Player count | 0.182571 | 0.120716 | 0.181476 | 0.120950 | 0.181476 | 0.009154 |
| Owner count | 0.175182 | 0.116844 | 0.175332 | 0.117585 | 0.175332 | 0.011911 |
| Lifetime minutes | 0.171967 | 0.112334 | 0.171460 | 0.112196 | 0.171460 | 0.006912 |
| Known recent minutes | 0.131889 | 0.092807 | 0.130631 | 0.092403 | 0.130631 | 0.003419 |
| Catalog-order dummy | 0.021824 | 0.015385 | 0.022016 | 0.015744 | 0.022016 | 0.011213 |

Fractions use a 0–1 scale. Player-count test Recall@10 is 18.15%, with 0.9154%
catalog coverage. HitRate equals Recall because each stage has one positive.
Coverage is identical across stages because recommendations depend on the same
frozen histories, not stage relevance labels. Global popularity has low catalog
coverage and no personalized preference beyond ownership exclusions.

## Assumptions

- The completed Pass 3 split is present and matches evaluation configuration.
- Snapshot library recovery is a benchmark, not future purchase or enjoyment prediction.
- No timestamps exist to support chronological holdout or a current recent-interest claim.

## Known Issues

- Separate Pass 1 normalized source-table deliverables remain outstanding; this
  baseline consumes the working, verified evaluation-split interface.
- Popularity concentrates recommendations in a small part of the catalog.
- Recent zero conflates reported zero with the original scraper's absent-field default.
- Exact playtime sums use floating-point arithmetic; record the environment for reproduction.
- Run concurrent experiments with separate model/metrics/output paths.
- Raw data, previews, and user-level derived datasets must remain excluded from Git.

## Open Questions

- Does item-item collaborative filtering improve ranking or coverage over player count?
- How sensitive are later model results to support thresholds, using validation only?
- Source timestamps, independent application validation, and friendship semantics remain future work.

## Recommended Next Pass

Pass 5 — Item-Item Collaborative Filtering.

## Suggested First Task

Read `docs/popularity_baseline.md` and `docs/evaluation_protocol.md`. Implement
training-only cosine item similarity, compare ownership versus played/weighted
signals, and evaluate against the selected player-count baseline with unchanged
split, candidate catalog, history exclusions, and macro/coverage definitions.
Do not select configurations on test results or use full-source interaction totals.


## Pass specification and acceptance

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
