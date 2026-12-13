# Popularity baseline — Pass 4

## Reproduction

Run from the repository root in the `steam_recommender` environment:

```bash
# Only if the Pass 3 split is absent or intentionally being rebuilt:
python scripts/evaluate_dummy.py
python scripts/benchmark_models.py
```

The benchmark reads the existing frozen split, verifies all artifact hashes, and
checks the split settings against `configs/evaluation.yaml`. It never silently
rebuilds or changes holdouts. Model definitions, validation selection criterion,
and saved-model/metrics paths are configured in `configs/model.yaml`.
`--config` and `--model-config` select alternate configuration files.

## Definitions and fitting

All statistics are fitted exclusively from `train.parquet`. Sparse training
users and unplayed training ownership remain available, as specified by Pass 3.
Unique user/application keys are checked before fitting, so duplicate rows cannot
inflate scores. Only applications in the fixed training-supported catalog can
be recommended.

| Mode | Training score |
| --- | --- |
| `player_count` | Distinct users with lifetime minutes >0 |
| `owner_count` | Distinct observed owners, including zero-playtime ownership |
| `total_playtime` | Sum of lifetime minutes |
| `recent_playtime` | Sum of known recent minutes at scrape time |

Sort descending by score, then ascending app ID for ties. The ranked global list
is filtered by each user's exclusion set; unknown users get the same global
ranking with their supplied exclusions. Empty inventories and short lists are
supported. `PopularityRecommender.save/load` persists aggregate item scores and
the selected mode, with no user-level histories in the model file.

Recent aggregates are lower bounds: 267 training observations in the eligible
catalog have quarantined/unknown recent values. Those observations contribute no
known minutes; an entirely unknown item aggregate uses zero for ordering, while
the unknown-observation count stays explicit. This is not a claim of inactivity.
Original source zeros also conflate reported zero with the scraper's default.
No weight coefficients, caps, or interaction labels were changed.

## Selection and evaluation

Reuse the [Pass 3 evaluation protocol](evaluation_protocol.md), fixed training
set, 27,201-item inventory, seed, exclusions, and 73,084 users per stage. The
21 validation and 23 test targets outside that inventory remain in denominators.
Validation/test never contribute to popularity counts or sums. The dummy is
recomputed on the identical inputs and reproduces its Pass 3 metrics exactly.

Select the popularity mode using **validation NDCG@10**, before computing test
results. Configured mode order breaks exact validation-score ties. All modes'
test scores are descriptive comparisons; the winner is never reselected using
test. There is no validation refit or changed catalog for test.

Catalog coverage@K = distinct items recommended across evaluated users in their
first K positions / 27,201. This is a global union fraction, not a per-user mean,
and includes all eligible items in the denominator. It can exceed K/catalog size
because exclusion sets differ between users. No evaluated users means undefined
coverage; an empty catalog with evaluated users yields zero. Coverage is optional
in the evaluator, preserving the existing Pass 3 result schema by default.

For deployment, supply the complete known library as exclusions, including
unplayed games. For the held-out-library benchmark, supply training ownership.
No deployed new-game quality is inferred from this snapshot benchmark.

## Full-source results — 2026-12-12

Source revision: `d31fadbdcea69f26d3a3a6515607be1a23293303`.
Player count was selected on validation NDCG@10 (0.120716).

| Mode | Validation Recall@10 | Validation NDCG@10 | Test Recall@10 | Test NDCG@10 | Test HitRate@10 | Coverage@10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Player count (selected) | 0.182571 | 0.120716 | 0.181476 | 0.120950 | 0.181476 | 0.009154 |
| Owner count | 0.175182 | 0.116844 | 0.175332 | 0.117585 | 0.175332 | 0.011911 |
| Lifetime minutes | 0.171967 | 0.112334 | 0.171460 | 0.112196 | 0.171460 | 0.006912 |
| Known recent minutes | 0.131889 | 0.092807 | 0.130631 | 0.092403 | 0.130631 | 0.003419 |
| Catalog-order dummy | 0.021824 | 0.015385 | 0.022016 | 0.015744 | 0.022016 | 0.011213 |

Fractions above are on a 0–1 scale. Selected test Recall@10 is 18.15% and
coverage@10 is 0.9154%. With one held-out positive, HitRate@K equals Recall@K.
Coverage is identical across stages for each model because users, histories,
rankings, and inventory are frozen; only the relevance labels differ.

Player count improves retrieval over the dummy and owner count on this split.
Its lower coverage illustrates concentration in globally popular games. These
results establish the baseline for personalized models; they do not establish
enjoyment, causal engagement, or performance for sparse/private Steam users.

## Artifacts and validation

- Required metrics: `artifacts/metrics/popularity.json` (generated, ignored).
- Selected model: `artifacts/models/popularity.json` (generated, ignored).
- Reviewable aggregate copies: `reports/evaluation/popularity.json` and `.csv`.
- Reports record the split-manifest hash, training-file hash, selected-model hash,
  validation selection rule, every mode's stage/K metrics, and source provenance.
- No new dependencies or user-level tracked files were added.

Unit tests cover hand-counted statistics, ties, row-order independence, missing
recent values, exclusion sets, unknown users, short/empty inventories, model
roundtrip, malformed/duplicate training rows, exact coverage, validation selection,
repeatability, hidden-playtime independence, and manifest tampering. The full run
uses the same input fingerprints and reproduces the Pass 3 dummy scores.

Keep separate output/model paths for separate runs. Split artifacts and raw data
must remain unchanged. Rebuild with the recorded environment for exact numeric
reproduction; playtime sums use floating-point arithmetic. The separate Pass 1
canonical source tables remain outstanding; this baseline consumes the working
evaluation-split interface.

Next: Pass 5 item-item collaborative filtering, compared against this selected
player-count baseline under the same frozen protocol.
