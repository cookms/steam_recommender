# Current handoff

Updated: 2026-12-13. Latest implementation: **Pass 5 complete**.
Next modeling assignment: **Pass 6 — Implicit ALS**.

## Read first

1. [AGENTS.md](AGENTS.md): persistent instructions and engineering standards.
2. [ARCHITECTURE.md](ARCHITECTURE.md): implemented components and boundaries.
3. [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md): roadmap and acceptance links.
4. [Pass 6](docs/development/pass_06.md): next assigned scope.
5. [Item CF report](docs/item_similarity.md), [popularity baseline](docs/popularity_baseline.md),
   and [evaluation protocol](docs/evaluation_protocol.md): fixed comparison contract.

## Verified workspace

- Repository: `C:/Users/mscoo/GIT_projects/steam-recommender`.
- Branch: `dev-pass1`; existing conda environment: `steam_recommender`.
- Interpreter: `C:/Users/mscoo/miniforge3/envs/steam_recommender/python.exe`.
- Python 3.12.13, NumPy 2.5.3, SciPy 1.18.1, DuckDB 1.5.6.
- Substantial earlier work remains uncommitted and was preserved. No commits made.
- Before editing, verified the branch, working tree, actual implementation,
  split counts/settings, and initial checks against the previous handoff.
  No discrepancies found: 96 tests passed, Ruff and diff checks passed.

## Completed work and separate gap

Passes 0, 2, 3, 4 and 5 are complete; detailed evidence is in
[the pass records](docs/development/README.md). Pass 1 remains partial: the real
`users.parquet`, `games_source.parquet`, `ownerships.parquet`, and
`friendships.parquet` source tables are still outstanding. Later models consume
verified evaluation artifacts produced through `audited_ownership_source()`;
those artifacts do not resolve the separate canonical-table gap.

Pass 5 adds three training-only cosine signals, deterministic top-100 neighbors,
weighted history scoring, ownership exclusions, private model persistence,
validation selection, full-source comparison and aggregate JSON/CSV reporting.
See [Pass 5](docs/development/pass_05.md) for changed files, decisions and checks.
No ALS or metadata work was started, and no dependencies were added.

## Frozen benchmark and current results

- Source revision: `d31fadbdcea69f26d3a3a6515607be1a23293303`.
- Seed 42; at least 5 engaged games; one validation and one test target;
  at least 3 training positives remain. Positive means lifetime minutes >0.
- 73,084 users per stage; 27,201 items with at least 5 training-engaged users.
- 21 validation and 23 test targets outside the catalog remain in denominators.
- Fit only `train.parquet`. Keep training/history/catalog frozen for both stages.
  Select on validation; never select on test or refit validation before test.
- Benchmark excludes all training ownership, including unplayed games.
  Deployment excludes the full known library. Unobserved pairs are unknown.

| Model | Validation NDCG@10 | Test Recall/HitRate@10 | Test NDCG@10 | Coverage@10 |
| --- | ---: | ---: | ---: | ---: |
| Player count | 0.120716 | 0.181476 | 0.120950 | 0.009154 |
| Played item CF | 0.110409 | 0.188400 | 0.111443 | 0.115768 |

Played won validation NDCG@10 among CF signals (ownership: 0.080414;
log playtime: 0.109309). Only selected CF was evaluated on test. CF improves test
recall by 0.692 percentage points and coverage by about 12.65x, but lowers NDCG.
Pass 5 meets its meaningful-difference criterion; popularity remains the stronger
NDCG baseline. The configured popularity benchmark/default was preserved.
Player count exactly reproduced Pass 4 for both stages, all K and all metrics.
The persisted CF artifact exactly reproduced validation before test evaluation.

## Reproduction and actual validation

From the repository root in the existing environment:

```bash
python -m pytest -q
python -m ruff check .
git diff --check
python scripts/benchmark_item_similarity.py
# Rebuild the split only if missing or deliberately changing the protocol:
# python scripts/evaluate_dummy.py
# Existing popularity reproduction: python scripts/benchmark_models.py
```

Final code checks: **102 tests passed; Ruff passed; git diff --check passed**
(existing Git LF/CRLF normalization warnings only). Full-source Pass 5 benchmark
passed, required/report JSON copies match exactly, and baseline reproduction
passed. Updated documentation links resolve; all 20 pass records remain present.

Generated/ignored: `data/processed/evaluation/*`,
`artifacts/models/item_similarity.npz`, `artifacts/metrics/item_similarity.json`,
and the prior popularity artifacts. The CF NPZ contains opaque user IDs and
training histories: never track or publish it. Aggregate reviewable results:
[item CF JSON](reports/evaluation/item_similarity.json) /
[CSV](reports/evaluation/item_similarity.csv).

Ownership/played/log fit times were 213.89/90.89/90.92 seconds. Final sparse
arrays use 304.0/178.8/178.8 MiB, excluding working buffers and Python objects;
these are not peak RSS measurements. Block cosine avoids a 5.51 GiB dense matrix,
but exact fitting remains expensive for huge libraries. Parameters and hashes
are recorded in the aggregate JSON. Reproduce numeric results in the recorded
environment and use separate artifact/output paths for concurrent experiments.

## Next concrete task and remaining limitations

Implement Pass 6 implicit ALS with explicit confidence definitions and a small
validation-only parameter search. Preserve this split/catalog and compare against
both player count and played CF. Save reproducible model artifacts, parameters,
data fingerprints, fit time, ranking metrics and coverage as specified in Pass 6.
Read existing helpers before adding new ones. Do not treat the Pass 1 gap as an
automatic prerequisite; reconcile it only if the assigned task needs those tables.

Snapshot data has no event chronology. Recent zeros include source defaults;
recent aggregates are lower bounds. No review-author user join is supported.
Item CF uses catalog-supported fitted history, a directed truncated neighbor
graph and app-ID fallback for zero scores/unknown users. Live personalization
updates need a future history-ingestion interface. Independent application
validation and friendship semantics remain future source work.
