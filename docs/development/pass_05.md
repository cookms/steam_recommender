# Pass 05 — Item-Item Collaborative Filtering

Status: **Complete** (2026-12-13).

[Roadmap](../../DEVELOPMENT_PLAN.md) · [Current handoff](../../HANDOFF.md)

## Implementation record — 2026-12-13

- Reconciled the actual branch (`dev-pass1`), substantial prior uncommitted work,
  saved split and implementation against the handoff before editing. No
  discrepancies found. Initial checks: 96 tests passed; Ruff and diff checks passed.
- Added `models/item_similarity.py`: training-only ownership, played and log1p
  lifetime signals; item-normalized cosine, no self edges, deterministic top-100
  neighbors, weighted history aggregation, ownership exclusions and zero-score
  app-ID fallback. History uses the unchanged training catalog only.
- Added `evaluation/item_similarity_benchmark.py`, thin
  `scripts/benchmark_item_similarity.py`, and `configs/item_similarity.yaml`.
  Select on validation NDCG@10; evaluate only the selected CF artifact on test
  against recomputed player count, with frozen training/catalog/exclusions.
- Selected private CSR history/graph artifacts persist in ignored NPZ without
  pickle; reports link exact source/split/training/model hashes. Roundtrip
  validation is checked before test evaluation. No dependencies added.
- Added `tests/test_item_similarity.py` and [the technical report](../item_similarity.md).
  Updated README and architecture to describe the implemented component.
- Sparse representation chosen before the full run: a dense float64 catalog
  similarity matrix requires 5.51 GiB before buffers; 128-item blocks need
  26.56 MiB of dense scores. Final sparse bytes and actual fit times are reported.
  Block size bounds score-buffer memory, not total process memory or CPU cost.
- Full training library diagnostic: maximum 33,707 items; sum of squared
  library sizes 108,140,229,026 before catalog filtering. No users are removed
  or resampled to reduce this cost.
- Environment: existing `steam_recommender`, Python 3.12.13, NumPy 2.5.3,
  SciPy 1.18.1, DuckDB 1.5.6. Branch and earlier work preserved; no commits made.

### Checks and acceptance evidence

- Implementation check: **102 tests passed**, Ruff passed, `git diff --check`
  passed (Git emitted existing LF/CRLF normalization warnings).
- `python scripts/benchmark_item_similarity.py`: passed on the full frozen split.
  Binary played selected on validation NDCG@10 (0.110409), versus ownership
  0.080414 and log playtime 0.109309. Only selected CF evaluated on test.
- Selected test Recall/HitRate@10: **0.188400**, NDCG@10: **0.111443**,
  coverage@10: **0.115768**. Player count reproduced Pass 4 exactly for every
  stage/K/metric: test recall 0.181476, NDCG 0.120950, coverage 0.009154.
- Acceptance met by meaningful difference: CF improves recall by 0.692 percentage
  points and coverage by about 12.65×, while NDCG decreases. Popularity remains
  the stronger NDCG baseline; no claim of across-metric superiority or promotion.
- Persisted selected artifact exactly reproduced full validation before test.
  Aggregate reports are `reports/evaluation/item_similarity.json` and `.csv`;
  ignored required metrics and private model are under `artifacts/metrics/` and
  `artifacts/models/`. JSON/required-metrics copies match exactly.
- Ownership/played/log fit times: 213.89/90.89/90.92 seconds; validation:
  33.45/29.01/29.35 seconds. Final sparse arrays: 304.0/178.8/178.8 MiB.
  These are representation sizes, not process peak memory.
- Local links in the updated root/pass/report documents resolve; all 20 pass
  specifications remain present. Final required checks are recorded in the handoff.

### Decisions and limitations

Signal weights apply to both cosine columns and query-history aggregation.
Log weighting is ln(1 + lifetime minutes), with no recent signal, learned cap or
held-out data. Top-neighbor truncation creates a directed graph. Zero-score
fallback uses ascending app ID; unknown users use that fallback. Live library
updates require a future history-ingestion interface; callers can already supply
full-library deployment exclusions. Private artifacts contain opaque training
user IDs and histories and must never be tracked. Concurrent experiments need
separate artifact/output paths. Exact floating-point reproduction is scoped to
the recorded environment. The separate Pass 1 canonical-table gap remains open.

### Next concrete task

Pass 6 — Implicit ALS. Read [its specification](pass_06.md), preserve the frozen
split/catalog, and compare validation-selected ALS against both player count and
played item CF. Keep confidence definitions explicit and record reproducibility,
serialization, runtime and coverage. Do not reopen the Pass 1 gap unless the
assigned work needs those source tables.

## Pass specification and acceptance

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

## Implementation constraints

Read [the selected popularity baseline](../popularity_baseline.md) and [the frozen evaluation protocol](../evaluation_protocol.md). Fit item similarity from training only; compare ownership, binary played, and playtime-weighted inputs. Keep the split, catalog, and exclusions fixed. Choose configurations on validation, then report test against player count. Add deterministic tie, exclusion, persistence, and hand-computed cosine tests as appropriate. Do not begin ALS or metadata collection in this pass.
