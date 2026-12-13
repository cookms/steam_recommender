# Pass 00 — Repository Bootstrap

Status: **Complete**.

[Roadmap](../../DEVELOPMENT_PLAN.md) · [Current handoff](../../HANDOFF.md)

## Implementation record

Bootstrap package, YAML configuration, path/logging helpers, dependency declarations, tests and CI are implemented. The original Pass 0 handoff is retained below as historical evidence; its offline-install limitations describe that run, not the current environment.

## Pass specification and acceptance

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

## Historical bootstrap handoff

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
