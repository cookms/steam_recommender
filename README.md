# Steam Game Recommendation System

A production-oriented portfolio project for building, evaluating, and eventually serving a multi-signal Steam game recommender using ownership/play-history data, Steam metadata, and review signals.

## Current status

**Pass 0 — Repository Bootstrap** is complete. The repository currently provides an installable Python package, configuration loading, path/logging utilities, tests, lint configuration, and CI. No recommendation models or Steam API ingestion are implemented yet.

## Setup

Python 3.11+ is recommended.

```bash
python -m venv .venv
```

Activate the environment, then install the project with development tools:

```bash
pip install -e ".[dev]"
```

Run the bootstrap checks:

```bash
pytest
ruff check .
```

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

See `STEAM_RECOMMENDER_DEVELOPMENT_PLAN.md` for the full architecture and staged roadmap.
