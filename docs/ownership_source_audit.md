# Ownership source preparation audit — 2026-12-06

This document records the preparation-stage findings. The subsequent
[Pass 2 interaction policy](interaction_policy.md) and
`reports/data_audit/audit_summary.json` add full ownership duplicate/conflict
checks, playtime semantics, reference coverage, and activity/retention analyses.
The preparation counts below are raw CSV counts, before those analytical exclusions.

## Provenance and scope

Repository: [steamgamerecommender/data_files_public](https://huggingface.co/datasets/steamgamerecommender/data_files_public).
Downloaded commit: `d31fadbdcea69f26d3a3a6515607be1a23293303`.
All 18 original files (637,235,304 bytes) were downloaded into
`data/raw/ownership/`: sixteen CSVs, the original README, and `.gitattributes`.
The local `download_manifest.json` records revision, UTC completion dates, relative
paths, byte sizes, and SHA-256 hashes. Repeating a partition download reused the
existing files through Hugging Face's local metadata/cache.

The source README describes anonymized sequential user identifiers, API collection
using snowball sampling, and partition overlap. Games metadata is distributed
across partitions, so a partition's catalog is not necessarily complete. This
rules out assuming compatibility with review-author SteamIDs. These are source
claims, not independent identity or coverage validation.

Only source preparation was performed: no canonical parquet ingestion, interaction
weighting, filtering, splits, or models. Earlier synthetic canonical ingestion
code remains provisional and was not run on these files.

## Exact observed CSV headers

All four partitions have identical headers for each corresponding file. Original
capitalization and field order are preserved in generated CSV previews.

| File | Exact ordered columns |
| --- | --- |
| `friends.csv` | `user1`, `user2` |
| `games.csv` | `id`, `name`, `numReviews`, `avgReviewScore`, `price`, `genres`, `tags`, `description`, `numFollowers` |
| `users.csv` | `id` |
| `users_games.csv` | `user_id`, `game_id`, `playtime_2weeks`, `playtime_forever` |

The first-N previews suggest integer-like strings for identifiers, playtimes,
review counts/scores, and follower counts; number-like strings for price; and
strings for names, genres, tags, and descriptions. These are **lexical inferences
from preview rows**, not canonical types or full-column validation. In particular,
numeric-looking identifiers remain strings and playtime units are not inferred
from integer syntax. List encodings in genre/tag fields still need examination.

## Full-file statistics

The sampler parsed every CSV record to EOF. Counts below exclude headers and do
not deduplicate users, edges, games, or ownership pairs within/across partitions.

| Partition | users.csv rows | games.csv rows | users_games.csv rows | friends.csv rows |
| --- | ---: | ---: | ---: | ---: |
| 0 | 20,000 | 4 | 1,468,613 | 2,046,728 |
| 20000 | 20,000 | 33,923 | 16,505,007 | 3,262,429 |
| 39935 | 20,000 | 42 | 5,551,843 | 3,242,211 |
| 59526 | 20,000 | 119 | 1,703,290 | 1,448,765 |

Full-file empty/whitespace-only missing counts are zero in every field except
`games.csv.description`: 8 in partition `20000` and 1 in partition `39935`.
Literal strings such as `NA` and `null` do not count as missing. These counts do
not establish the absence of source-specific missing-value sentinels.
No CSV syntax or record-width failures were encountered across the sixteen files.
This is not semantic schema validation or duplicate/foreign-key validation.

## Generated inspection artifacts

- First-N previews: `data/sample/ownership_preview/<partition>/<original_filename>`.
- First-N report: `data/sample/ownership_preview/schema_report.json`.
- Uniform reservoir previews and report: `data/sample/ownership_preview/random/`.
- Default sample size: up to 1,000 rows per CSV. The game files for `0`, `39935`,
  and `59526` therefore contain only 4, 42, and 119 preview rows respectively.
- Reports label full-file row/missing counts separately from sample-based types,
  missing counts, and example values. Long examples are truncated to 200 characters.
- Samples preserve field values and column names, but independent file samples
  are not relationally consistent. They must not be used as model training data
  or canonical ingestion fixtures without a separate construction step.
- Reports and previews can contain user-level identifiers and are gitignored;
  this tracked audit contains headers and aggregate observations only.

## Unresolved questions and next steps

1. Pass 2 corroborated minute units and a two-week recent window through upstream
   scraper/API field documentation. The scraper fills absent recent fields with
   zero. Individual scrape dates and the historical producer revision remain unknown.
2. Inspect sentinel values, numeric ranges, price units, genre/tag encodings, and
   free-text conventions before choosing canonical types or transformations.
3. Pass 2 quantified ownership duplicates/conflicts across the union: 1,041,930
   redundant nonconflicting rows and 4,027 conflicting pairs. Audited ownerships
   have complete user/catalog references; friendship coverage remains unaudited.
4. Establish friendship directionality, symmetry, and self-edge conventions.
5. Validate application-ID syntax/range and distinguish that from actual Steam
   catalog existence. The source README does not independently validate the IDs.
6. Complete the remaining Pass 1 audit, select evidence-based canonical mappings
   and duplicate rules, and build separate small relational fixtures before using
   the provisional canonical ingestion pipeline on real source data.
