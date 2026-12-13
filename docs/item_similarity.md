# Item-item collaborative baseline — Pass 5

Run in `steam_recommender` after preparing the frozen Pass 3 split:

```bash
python scripts/benchmark_item_similarity.py
```

The CLI verifies every split checksum and checks the saved split settings against
`configs/evaluation.yaml`. Experiment settings live in
`configs/item_similarity.yaml`; `--config` and `--model-config` override these
files. No source download, split rebuild, or test refit occurs.

## Model definition

Fit a user-by-item matrix X exclusively from `train.parquet`, including sparse
training users. Restrict history columns and recommendations to the unchanged
training-supported catalog. Out-of-catalog history does not contribute to scores;
all training ownership still participates in recommendation exclusions.

| Signal | Matrix entry and query-history weight |
| --- | --- |
| `ownership` | 1 for accepted ownership, including unplayed games |
| `played` | 1 when lifetime minutes >0, otherwise 0 |
| `log_playtime` | ln(1 + lifetime minutes) |

Unplayed ownership is weak evidence in the ownership variant, never an explicit
negative. Recent minutes and held-out playtime are unused. Log weighting reduces
the effect of extreme lifetime totals without selecting an arbitrary cap.

Normalize each item column by its L2 norm. Cosine(i,j) is the dot product of
normalized columns; zero-norm columns have zero similarity. Remove self edges,
then retain up to 100 positive neighbors per seed item, descending cosine then
ascending app ID. Truncation makes the retained graph directed even though the
untruncated cosine matrix is symmetric. No shrinkage or support heuristic is used.

For each user, sum seed weight × retained cosine over training-history seeds.
Filter the caller's ownership exclusions, sort descending total score then
ascending app ID, and fill any remaining zero-score positions by ascending app ID.
Unknown users receive that same deterministic zero-score fallback. Empty catalogs,
exhausted catalogs and short rankings are supported.

The benchmark supplies all training-owned exclusions, including unplayed games.
Deployment callers must supply the complete known library instead. Model history
remains the fitted training history; the interface does not ingest a new live
library as personalization evidence. This is a snapshot library-recovery model,
not a claim about future purchases or enjoyment.

## Representation and selection

A dense 27,201-square float64 similarity matrix needs 5,919,155,208 bytes
(5.51 GiB) before temporaries. CSR history and a sparse top-100 graph avoid that
allocation. Cosine fitting uses 128-item blocks: at most 27,853,824 bytes of dense
scores per block on this catalog. Sparse multiplication intermediates, training
index arrays, normalized history and Python graph buffers consume additional
memory; block bytes and final sparse-array bytes are not process peak memory.
Fitting still considers all column pairs; this bounds memory rather than making
training subquadratic. Very large libraries can make sparse multiplication costly.
The full training file has a maximum library of 33,707 items and sum of squared
per-user ownership counts of 108,140,229,026 before catalog filtering. This is a
cost diagnostic, not a reason to drop users or resample the comparison.

Compare all three signals on validation NDCG@10. Configured signal order breaks
exact selection ties. Neighbor count and block size are fixed in advance, not
tuned on test. Only the selected collaborative configuration is evaluated on test;
player count is recomputed on the same fixed inputs for both stages. The loaded
selected artifact must exactly reproduce its validation summary before test runs.
Metrics, coverage, and unreachable-target denominators use the unchanged
[evaluation protocol](evaluation_protocol.md).

## Artifacts

- `artifacts/models/item_similarity.npz`: selected model, generated and ignored.
  Contains catalog IDs, opaque training user IDs, CSR training history and CSR
  neighbor graph plus version/signal/neighbor metadata. **Contains user-level
  information; never track or publish it.** Loads without pickle.
- `artifacts/metrics/item_similarity.json`: generated required metrics copy.
- `reports/evaluation/item_similarity.json` and `.csv`: aggregate review copies.
  JSON records source provenance, exact training/split/model hashes, selection,
  representation sizes, fit/validation timings and macro ranking/coverage metrics.

No dependencies were added. Unit and integration tests check hand-computed binary
and log-weighted cosines, zero norms, self removal, top-neighbor ties, history
weighting, ownership exclusions, unknown users, row/block independence, malformed
training, empty catalogs, artifact roundtrips, validation selection, repeated
metrics, hidden-playtime independence and split tampering.

## Full-source results — 2026-12-13

The unchanged split has 73,084 users per stage and 27,201 candidate items.
All 21 validation and 23 test targets outside the catalog remain in denominators.
Binary played won validation NDCG@10 **among the three CF signals**. Popularity
remains better on NDCG; this is a recall/coverage tradeoff, not an overall win.

| Model | Validation Recall@10 | Validation NDCG@10 | Test Recall/HitRate@10 | Test NDCG@10 | Coverage@10 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ownership CF | 0.141590 | 0.080414 | — | — | 0.161134 |
| Played CF (selected) | 0.189631 | 0.110409 | 0.188400 | 0.111443 | 0.115768 |
| Log-playtime CF | 0.187647 | 0.109309 | — | — | 0.114113 |
| Player count | 0.182571 | 0.120716 | 0.181476 | 0.120950 | 0.009154 |

Coverage is a fraction of the entire catalog and is identical across stages for
the frozen selected model. Nonselected CF test results are deliberately not
computed. Played CF improves test Recall@10 by 0.692 percentage points (about
3.82% relative) and coverage by about 12.65×, while NDCG@10 declines by 0.009507.
This satisfies the pass's meaningful-difference criterion; retain player count
as the established stronger NDCG baseline. No test-driven tuning or promotion
was performed. The recomputed player-count summaries exactly match Pass 4 for
both stages, all K values and all metrics.

| Signal | Fit seconds | Validation seconds | Final sparse arrays (MiB) |
| --- | ---: | ---: | ---: |
| Ownership | 213.89 | 33.45 | 304.0 |
| Played | 90.89 | 29.01 | 178.8 |
| Log playtime | 90.92 | 29.35 | 178.8 |

Every graph has 2,720,100 edges. Ownership history has 23,807,549 nonzeros;
played/log histories have 12,867,791. These sizes omit working buffers and Python
objects and are not peak RSS measurements. Reproduction environment:
Python 3.12.13, NumPy 2.5.3, SciPy 1.18.1, DuckDB 1.5.6 in the existing
`steam_recommender` conda environment. The saved selected model exactly
reproduced validation after loading and was then used for test.

The aggregate [JSON](../reports/evaluation/item_similarity.json) and
[CSV](../reports/evaluation/item_similarity.csv) contain full K=5/10/20 results
and hashes. Split-manifest SHA-256:
`7859e5d289220d762439dd76c908e0483433a01e5c604aea4a6888575d382915`.
Selected-model SHA-256:
`5bf03d2d2975df9c99cb5cbe95466ae88d59925678a3a5d949237f86ae0d103c`.
