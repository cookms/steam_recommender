# Pass 1 ownership ingestion contract and source audit

## Evidence available on 2026-12-06

The initial implementation found only `.gitkeep` placeholders under `data/`.
Subsequent preparation downloaded all real source partitions and generated
streaming previews. See [the observed source audit](ownership_source_audit.md)
for exact headers, full-file counts, provenance, and outstanding questions.
The source README identifies user IDs as anonymized; there is no basis for a
user-level Steam review join. Playtime units and canonical rules remain unverified.

The tracked CSV files under `data/sample/` are **synthetic contract fixtures**,
created for tests. They are not sampled real observations. Once the real source
is audited, document its schema and semantics before creating its canonical
ingestion manifest. If it uses nested JSON, lists, or another format, add a
source adapter based on that evidence; the current reader supports CSV only.

## Exact fixture source schemas

UTF-8 CSV with one header row, comma separator, standard CSV quoting, and empty
fields as null. All fields are read as strings before explicit conversion.
Literal `NA`, `null`, and similar strings are not treated as missing user IDs.

| File | Exact source fields | Meaning in the fixture |
| --- | --- | --- |
| `users.csv` | `User ID` | Opaque synthetic user identifier |
| `games.csv` | `App ID`, `Game Name` | Integer application identifier and synthetic name |
| `ownerships.csv` | `User ID`, `App ID`, `Lifetime Minutes`, `Last Two Weeks` | One library record; lifetime and last-two-week minutes |
| `friendships.csv` | `User ID`, `Friend ID` | Directed edge; reverse direction is a separate observation |

`configs/ingestion.sample.yaml` maps these exact source fields to canonical fields
and explicitly declares the fixture's units and identifier provenance. Header
normalization lowercases, trims, and replaces punctuation/whitespace with `_`.
Normalized header collisions and ambiguous mappings fail. Unmapped source columns
are listed in the audit and excluded from the canonical tables.

## Running ingestion

Use the `steam_recommender` environment:

```powershell
conda activate steam_recommender
python -m pip install -e ".[dev]"
python -m steam_recommender.data.ingest_ownership --config configs/ingestion.sample.yaml
```

This writes `users.parquet`, `games_source.parquet`, `ownerships.parquet`,
`friendships.parquet`, and `ingestion_report.json` under `data/interim/`.
These generated files are gitignored. Re-running replaces outputs. Use
`--output-dir PATH` to select another destination (relative to the working
directory). Paths inside a manifest are relative to the manifest's directory.

For real data, copy the sample manifest to a separate local manifest and replace
its paths and column mappings. `ownerships` is required. Other sources are optional:
without `users`, derive users from ownerships and both friendship endpoints;
without `games_source`, derive application IDs with null names; without
`friendships`, write an empty typed table. If explicit dimensions are supplied,
all references must exist in them; orphan records fail rather than expanding them.
An empty derived friendship table means no source was supplied, not evidence that
the population has no friendships. The audit lists all derived tables.

Set `playtime_unit` to `minutes` or `hours` only after checking source evidence.
Hours are converted to minutes, allowing fractional values. `user_id_kind` must
be `unknown`, `anonymized`, or `steam_id`; the latter is a provenance declaration,
not an identity verification algorithm. Record evidence in `user_id_evidence`
and `playtime_unit_evidence`. No network requests or Steam API validation occur.

## Canonical schemas and validation rules

| Table | Fields and pandas types | Unique key |
| --- | --- | --- |
| users | `user_id: string` | `user_id` |
| games_source | `app_id: int64`, `name: string` (nullable) | `app_id` |
| ownerships | `user_id: string`, `app_id: int64`, `playtime_forever: Float64`, `playtime_recent: Float64` (nullable) | `(user_id, app_id)` |
| friendships | `user_id: string`, `friend_user_id: string` | `(user_id, friend_user_id)` |

- IDs are stripped of surrounding whitespace. User IDs remain opaque strings,
  preserving leading zeros and integers larger than floating-point precision.
  User IDs are never cast to numbers or inferred to be SteamIDs.
- Application IDs accept decimal digits only, normalize leading zeros, and must
  be positive integers within uint32 range. This proves syntax/range only, not
  that an ID exists in Steam or represents a game rather than DLC/software.
- Keys cannot be null or blank. Game names and recent playtime may be absent.
  Lifetime playtime is required, finite, and nonnegative. Recent playtime, when
  present, must also be finite and nonnegative and cannot exceed lifetime playtime.
  This is an explicit consistency rule to revisit if real source semantics differ.
- Missing recent playtime stays null; zero means a reported zero. No absent
  recent-playtime field is invented as a zero, and missing lifetime values are
  never silently filled. Source sentinels require an evidence-based adapter.
- Exact duplicates **after canonical normalization** collapse and are counted.
  Conflicting duplicate keys fail, including differing playtimes or game names.
  No summing, maximum selection, or arbitrary first/last record selection occurs.
- Friendships remain directed. Repeated directed edges collapse; reverse edges
  remain distinct; self edges fail. No symmetry is inferred.
- Ragged records, blank records, malformed numbers, unexpected mapped fields,
  and missing required fields fail. Validation errors identify a table/field or
  a CSV record line. No rejected data is silently dropped. All source parsing,
  canonical validation, and foreign-key checks finish before writing outputs.
- Output rows are sorted by primary key. Parquet files have no pandas index.
  The report includes each supplied file's SHA-256, exact/normalized headers,
  mappings, ignored fields, raw row and blank-null counts, removed duplicates,
  declared semantics, and canonical statistics. It contains no run timestamp,
  so the same inputs/configuration produce an identical report.

## Required Pass 1 questions

| Question | Real dataset | Synthetic fixture |
| --- | --- | --- |
| Actual SteamID or anonymized? | Unknown; source provenance needed | Opaque synthetic IDs |
| Valid Steam application IDs? | Unknown; catalog/source evidence needed | Positive uint32 syntax only |
| Minutes or hours? | Unknown; source documentation needed | Minutes |
| Repeated user/application pairs? | Unknown | One identical duplicate; canonical unique key enforced |
| Recent playtime encoding? | Unknown | Last-two-week minutes; blank means unknown |
| Users with at least 2 owned games? | Pending data | 3 |
| Users with at least 5 played games? | Pending data | 2 |
| Users with at least 10 played games? | Pending data | 1 |
| Fraction of owned games with zero playtime? | Pending data | 2/17, approximately 11.76% |

Statistics count canonical user/application ownership pairs, not raw duplicated
rows or unique applications across all users. Played means lifetime playtime > 0
solely for these requested audit counts. No modeling weights, filtering policy,
or evaluation splits are introduced. There are four fixture users (one owns no
games), ten fixture games, seventeen canonical ownerships, two directed edges,
and two ownerships with missing recent playtime.

Pass 1 software is implemented against this synthetic contract. Raw source
preparation and independent inspection previews are now available, while canonical
source mappings, relational fixtures, and real-data acceptance remain pending.
Do not treat synthetic statistics as population findings or run this fixture
manifest against the real source files.
