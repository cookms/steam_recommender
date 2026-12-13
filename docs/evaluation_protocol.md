# Ranking evaluation protocol — Pass 3

Pass 4 now implements the [popularity baseline](popularity_baseline.md) under this
unchanged split and candidate protocol, adding optional catalog coverage reporting.

## Purpose and scope

The primary benchmark recovers held-out **engaged library items** from a snapshot.
It does not estimate future purchasing, predict event order, or measure genuinely
new-to-user recommendations. No interaction timestamps are available.

Rebuild the complete benchmark from the repository root in `steam_recommender`:

```bash
python scripts/evaluate_dummy.py
```

Configuration is in `configs/evaluation.yaml`. Source paths and the aggregation
memory limit come from `configs/data.yaml`. Both can be overridden with
`--config` and `--data-config`. Configured paths are repository-relative. This
command rebuilds the source-backed split and saves aggregate JSON/CSV results.
There is no negative sampling, model tuning, or popularity model in this pass.

## Explicit source boundary

`data.audit.audited_ownership_source()` exposes an ephemeral typed relation to
both the audit and evaluation preparation. It verifies original CSV headers and
download-manifest hashes and applies the exact Pass 2 rules across all partitions:
collapse exact duplicates, exclude conflicting pairs/invalid observations, and
quarantine recent > lifetime without discarding valid lifetime engagement.
User IDs stay strings, application IDs are int64, and playtime is in minutes.

Evaluation consumes this shared source relation rather than assuming the earlier
synthetic canonical pipeline is compatible with the real source. The separate
Pass 1 `users/games_source/ownerships/friendships.parquet` deliverables remain
outstanding; they are not required to reproduce this benchmark. Evaluation files
have their own explicit schema and provenance contract below.

## Four distinct observations

| Concept | Meaning |
| --- | --- |
| `observed_owned` | Every accepted library pair, including zero lifetime playtime |
| `observed_engaged` | Accepted pair with lifetime minutes >0 |
| `held_out_positive` | An engaged pair removed from training for validation or test |
| `unobserved_candidate` | Training-supported catalog item absent from the visible training library in this benchmark |

Owned but unplayed entries are **weak ownership**, never explicit dislikes or
negative training labels. They remain visible in training ownership and must be
excluded from recommendations. Non-hits in ranking metrics are unjudged items,
not supervised negative labels. No true-negative labels are generated.

## Deterministic per-user holdout

Defaults:

- Seed 42; at least 5 distinct engaged games per evaluated user.
- One validation and one test positive; at least 3 positives remain in training.
- Users below eligibility keep all their observations in training and are not
  silently added to the evaluation denominator.
- Every unplayed ownership remains in training.

For each user, engaged applications are ordered by the ascending SHA-256 digest of
UTF-8 `seed:len(user_id):user_id:app_id`, with application ID as the collision
tiebreaker. The first configured number become validation, the next become test,
and the rest remain in training. The length prefix makes opaque identifier
boundaries explicit. Seeded hash ordering is independent of CSV row order,
partition order, other users, and global random-number-generator state. The
manifest records this algorithm rather than relying on an unspecified SQL hash.

The split checks per-user holdout counts, training-positive minimums, and total
ownership conservation before writing. Input pairs are unique, and partition
membership is exclusive, so training/validation/test pairs are disjoint. Changing
cohort/item parameters never resamples targets to make a benchmark easier.
Multiple validation/test positives are supported when the user minimum leaves
the required training positives.

## Training support and leakage prevention

Candidate items require at least 5 distinct **training-engaged users**, computed
after withholding validation and test. Every training observation from sparse
users remains available for these counts. No full-audit support, held-out
playtime, future popularity, or test feedback is used for item eligibility.

This refines the Pass 2 provisional five-user/five-player cohorts: user eligibility
is a split-design condition; item eligibility is now recomputed from training
only. Training itself retains all accepted non-held-out observations. The item
support cutoff defines the recommendation inventory, not a silent removal of
training records. A user's training history may contain items outside that
inventory; diagnostics report users whose inventory-supported positive history
falls below the nominal minimum. This is not an iterative k-core filter.

Targets absent from the training-supported inventory are kept in ground truth.
They receive zero recall when unreachable, with their counts reported explicitly.
No users or targets are dropped or resampled after inspecting those labels.

## Candidate exclusions: benchmark versus deployment

For both validation and test, use the same frozen training set and inventory.
Exclude **all training-owned applications**, including unplayed ones. Each stage
has its own relevant labels, while the other stage's hidden items remain ordinary
unobserved candidates. A validation target is not supplied as a known interaction
or refitted into training before test. Later experiments that refit must declare
a separate protocol and rebuild training support; they cannot be compared as if
they used this frozen protocol.

For deployment-style new-game recommendations, exclude the **full known library**,
including engaged, unplayed, and any snapshot items withheld for this benchmark.
`evaluation.evaluator.deployment_candidates()` implements this separate rule.
Snapshot held-out labels are all members of that library, so they cannot assess
this deployment mode; future/out-of-library ground truth would be required.
The CLI deliberately rejects deployment mode as a snapshot evaluation protocol.

The evaluator checks every returned recommendation: unique, in the inventory,
outside visible training ownership, and no longer than requested. Violations
fail rather than silently correcting a broken recommender. No item-negative
subsampling is used: the entire eligible inventory is the candidate domain.

## Metric conventions

Scores are computed separately for validation and test, at K = 5, 10, 20 by
default, then macro-averaged over every eligible user. Users with unreachable
positives remain in that average. Binary relevance means engagement, not an
explicit like.

| Metric | Per-user definition |
| --- | --- |
| Precision@K | Relevant items retrieved in the first K positions / K |
| Recall@K | Relevant items retrieved / all relevant items for that user/stage |
| HitRate@K | 1 if any relevant item is retrieved, else 0 |
| NDCG@K | Binary DCG with discount `1/log2(rank+1)` divided by ideal DCG for `min(K, relevant_count)` positives |
| AP@K | Sum of Precision@rank at relevant retrieved ranks / `min(K, relevant_count)` |
| MAP@K | Macro mean of per-user AP@K |

Ranks start at 1. Short lists still divide precision by K, treating missing
positions as unretrieved. Empty per-user truth returns zero in standalone metric
functions, but evaluation cases must have nonempty truth. No evaluated users
means undefined (null) aggregate metrics; the source CLI refuses an empty cohort.
Duplicate predictions and nonpositive/noninteger K values are invalid.
The AP denominator is explicitly the truncated AP@K convention; comparisons to
libraries dividing by all relevant items must account for that difference.
With the default single positive per stage, recall equals hit rate, and AP equals
reciprocal rank when the positive is retrieved.

## Files and integrity

User-level artifacts are generated under gitignored `data/processed/evaluation/`:

| File | Schema / purpose |
| --- | --- |
| `train.parquet` | `user_id: string`, `app_id: int64`, `playtime_forever: float64`, nullable `playtime_recent: float64`; includes positive and unplayed training ownership |
| `validation.parquet` | Same schema, held-out engaged pairs only |
| `test.parquet` | Same schema, held-out engaged pairs only |
| `training_catalog.parquet` | `app_id: int64`, `support: int64`; distinct training-engaged-user support |
| `split_manifest.json` | Source revision/hashes/quality, settings, algorithm, counts, artifact SHA-256/byte sizes, DuckDB version |

Rows are sorted by user/application IDs before export. A rebuild invalidates the
old split completion manifest before replacing artifacts; successful completion
writes the new manifest last. The benchmark verifies every artifact checksum.
The multi-file output is not a transactional datastore; avoid concurrent rebuilds
to the same directory. Separate runs should use separate configured directories.

Aggregate-only, reviewable results are stored in:

- `reports/evaluation/catalog_order_dummy.json` — both stages, conventions,
  source/split provenance, cohort diagnostics, and macro metrics.
- `reports/evaluation/catalog_order_dummy.csv` — one row per stage/K.

JSON is the benchmark completion artifact and is written after the companion CSV.
The report includes the split-manifest SHA-256, linking it to exact split files.
Parquet byte encoding can vary with DuckDB versions, while deterministic split
membership is the reproducibility contract. All raw data, previews, and generated
user-level splits remain ignored. Only synthetic fixture records and aggregate
reports are suitable for tracking.

## Full-source sanity benchmark

Source commit: `d31fadbdcea69f26d3a3a6515607be1a23293303`.
The dummy ranks eligible applications by increasing app ID and learns nothing.
It verifies the framework; these scores are not a popularity baseline or a claim
of recommendation quality.

- 24,178,672 accepted owned pairs; 13,027,800 engaged pairs.
- 24,032,504 training-owned pairs; 12,881,632 training-engaged pairs.
- 73,084 evaluated users; 73,084 validation and 73,084 test positives.
- 27,201 items meet five training-engaged users.
- 21 validation and 23 test positives are outside that inventory, kept in metrics.
- One evaluated user has fewer than three inventory-supported training positives;
  its full training history still meets the three-positive condition.

| Stage | Precision@10 | Recall@10 | HitRate@10 | NDCG@10 | MAP@10 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Validation | 0.00218242 | 0.02182420 | 0.02182420 | 0.01538468 | 0.01347678 |
| Test | 0.00220158 | 0.02201576 | 0.02201576 | 0.01574439 | 0.01388799 |

Synthetic relational fixtures independently exercise row/partition/other-user
independence, multiple holdouts, weak ownership, sparse users, unreachable labels,
short rankings, leakage rejection, and repeated metrics. Metric unit tests use
hand-computed multi-positive examples instead of treating the dummy output as
proof that the formulas are correct.

Next: Pass 4's popularity baseline, fitted exclusively on these training files
and compared under this exact inventory, split, exclusions, and macro conventions.
Do not tune against the published test scores. Coverage/novelty/diversity and
popularity-bias diagnostics remain later work as planned.
