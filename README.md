# Steam Game Recommendation System

A production-oriented portfolio project for building, evaluating, and eventually serving a multi-signal Steam game recommender using ownership/play-history data, Steam metadata, and review signals.

## Current status

**Pass 4 — Popularity Baseline** is complete. Four training-only popularity
definitions are compared under the frozen Pass 3 protocol, with catalog coverage
and a persisted model selected on validation NDCG@10. Player count achieves test
Recall@10 of 18.15% and NDCG@10 of 0.12095. Separate Pass 1 canonical source tables
remain outstanding; models consume the verified evaluation-split interface.

## Setup

Python 3.11+ is recommended.

```bash
python -m venv .venv
```

Activate the environment, then install the project with development tools:

```bash
pip install -e ".[dev]"
```

Run the checks:

```bash
pytest
ruff check .
```

## Download source data and generate previews

Activate the existing environment and install the project dependencies:

```bash
conda activate steam_recommender
pip install -e ".[dev]"
python scripts/download_data.py
python scripts/generate_data_samples.py
```

The dataset is [steamgamerecommender/data_files_public](https://huggingface.co/datasets/steamgamerecommender/data_files_public).
`configs/data.yaml` pins an immutable revision and configures directories, selected
partitions, download workers, sample size, method, and seed. Configured paths are
relative to the repository root. CLI paths are relative to the working directory.
Run commands from the repository root after installing the package.

```text
data/raw/ownership/
├── README.md                   original source README, unchanged
├── .gitattributes              original source file
├── download_manifest.json      commit, UTC dates, filenames, sizes, SHA-256
├── 0/
├── 20000/
├── 39935/
└── 59526/
```

Each partition contains the original `friends.csv`, `games.csv`, `users.csv`, and
`users_games.csv`. The full snapshot is approximately 637 MB. Hugging Face also
creates a local `.cache/` directory for download metadata. Reruns reuse unchanged
files; keep that cache. A completed manifest pins an existing directory to one
commit. Use a separate `--raw-dir` to fetch another revision. The manifest's file
list accumulates successfully downloaded partitions; selection describes the
latest invocation. It is written only after all requested files are verified.

Download selected partitions or explicitly select the full snapshot:

```bash
python scripts/download_data.py --partitions 0 20000
python scripts/download_data.py --all
```

All default previews and `schema_report.json` are saved under
`data/sample/ownership_preview/`, preserving partition paths and exact column
names. Default previews contain the first 1,000 records (or all records for shorter
files). Every CSV is scanned to get exact full-file row and blank-value counts;
only the selected rows are retained in memory. Types and examples are inferred
from the sample and explicitly labeled as sample-based. Identifiers and field
values stay strings; no normalization or cleaning is performed. Empty and
whitespace-only values count as missing; source sentinel semantics remain unaudited.

For uniform reservoir samples without replacement, reproducible by seed and
relative source path:

```bash
python scripts/generate_data_samples.py --method random --rows 1000 --seed 42 --output-dir data/sample/ownership_preview/random
python scripts/generate_data_samples.py --partitions 0 --rows 100
```

Sampling reports include source hashes and the download revision when a manifest
exists. Sampling local CSVs without a manifest is supported; provenance is then
null. Each run's report lists the files processed in that run. Existing previews
from earlier selections are not deleted; use separate output directories to keep
different sampling runs. These previews are for schema inspection and are not
relationally consistent test or training datasets. Raw data, generated previews,
and their example-bearing reports are excluded from Git.

See [the observed source audit](docs/ownership_source_audit.md) for schemas and
full-file counts, and [the earlier synthetic ingestion contract](docs/ownership_ingestion.md)
for the provisional canonical implementation. Downloading and sampling do not run it.

## Full-population audit and interaction policy

```bash
python scripts/audit_data.py
jupyter nbconvert --execute --to notebook --inplace notebooks/01_data_audit.ipynb
```

The executed [audit notebook](notebooks/01_data_audit.ipynb) rebuilds the report
and plots all seven user/item activity distributions, engagement bands, candidate
functions A–E, and user/item filtering sensitivity. It checks source hashes against
the download manifest, combines all partitions, collapses exact ownership
duplicates, excludes conflicting pairs, and reports recent-playtime anomalies.
No preview samples are used for population findings.

The aggregate-only report is [audit_summary.json](reports/data_audit/audit_summary.json).
Figures are regenerated under `reports/figures/data_audit/` and embedded in the
notebook. DuckDB bounds aggregation memory using the configurable `audit.memory_limit`
and ignored temporary spill space under `data/interim/`. Audit settings also
configure descriptive duration bands, tested support minimums, and illustrative
coefficient scenarios. Output directories must be separate from raw data.

See [interaction_policy.md](docs/interaction_policy.md) for the evidence and exact
definitions. Positive engagement is lifetime playtime >0; unplayed ownership is a
weak observation and never a true negative. Provisional cohorts use five engaged
games per user and five engaged users per item, retaining 99.77% of engaged pairs
in their one-pass intersection. No permanent coefficients, universal strong-play
threshold, training feature table, or evaluation split is selected in this pass.

## Ranking evaluation

```bash
python scripts/evaluate_dummy.py
```

This rebuilds deterministic validation/test holdouts from all verified source CSVs,
writes user-level split parquet files under gitignored `data/processed/evaluation/`,
and evaluates an arbitrary ascending-app-ID dummy. It saves aggregate
[JSON](reports/evaluation/catalog_order_dummy.json) and
[CSV](reports/evaluation/catalog_order_dummy.csv) results. Configure seed, holdout
sizes, minimum training history, training-only item support, K, and output paths
in `configs/evaluation.yaml`.

The benchmark evaluates held-out library recovery. It excludes every training-owned
game, including unplayed ownership, while deployment recommendations must exclude
the full known library. Unplayed or unobserved pairs are never explicit negatives.
Validation/test use one frozen training set, and unreachable targets remain in
metric denominators. Read [the evaluation protocol](docs/evaluation_protocol.md)
before comparing models or interpreting scores. The dummy is a framework sanity
check; the popularity benchmark below provides the first fitted baseline.

## Popularity benchmark

```bash
python scripts/benchmark_models.py
```

Run after creating the Pass 3 split. This fits owner count, player count, lifetime
minutes, and known recent minutes from training only, then compares them with the
dummy on the same catalog and users. Configure definitions, validation selection,
and artifact paths in `configs/model.yaml`. Results include all five ranking
metrics plus catalog coverage at each configured K.

The selected model is saved to `artifacts/models/popularity.json`, required metrics
to `artifacts/metrics/popularity.json`, and aggregate review copies to
[JSON](reports/evaluation/popularity.json) / [CSV](reports/evaluation/popularity.csv).
See [the baseline report](docs/popularity_baseline.md) for definitions, results,
coverage denominators, exclusions, and reproduction commands.

## Item-item collaborative benchmark

```bash
python scripts/benchmark_item_similarity.py
```

Compare ownership, binary played and log-weighted lifetime cosine on validation,
then evaluate the selected saved model on test against player count. The split,
catalog, ownership exclusions and metric definitions stay fixed. Configuration is
in `configs/item_similarity.yaml`; aggregate JSON/CSV results are under
`reports/evaluation/item_similarity.*`. See [the model report](docs/item_similarity.md)
for scoring, sparse representation, artifact privacy and reproduction details.

## Repository layout

```text
configs/                  YAML configuration
src/steam_recommender/    reusable package code
tests/                    automated tests
data/raw/                  local raw data (gitignored)
data/interim/              generated intermediate data (gitignored)
data/processed/            generated processed data (gitignored)
data/sample/               small tracked fixtures
artifacts/                 generated model/metric artifacts
reports/                   analysis/report outputs
notebooks/                 analysis notebooks
```

## Development principle

The project proceeds in small passes. Reusable logic belongs in `src/`, data and model decisions must be reproducible, and later models should be compared against simpler baselines under the same evaluation protocol.

For a new agent, start with [AGENTS.md](AGENTS.md) and [HANDOFF.md](HANDOFF.md).
See [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md) for the roadmap,
[ARCHITECTURE.md](ARCHITECTURE.md) for component relationships, and
[docs/development/](docs/development/README.md) for individual pass specifications and records.
