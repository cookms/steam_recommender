# Initial interaction policy — Pass 2

Pass 3 now specifies the [evaluation protocol](evaluation_protocol.md): per-user
engaged holdouts, frozen training for validation/test, training-only item support,
unreachable-target accounting, and distinct benchmark/deployment exclusions.
Those definitions refine the provisional cohort procedure below without changing
ownership/engagement labels or choosing permanent weighting coefficients.

## Scope and evidence

This policy is based on the **full** ownership snapshot at Hugging Face commit
`d31fadbdcea69f26d3a3a6515607be1a23293303`, not preview samples. Reproduce it with
`python scripts/audit_data.py` or execute `notebooks/01_data_audit.ipynb`.
The aggregate report is `reports/data_audit/audit_summary.json`; it records input
hashes, partitions, software versions, parameters, exclusions, exact counts,
distributions, strength comparisons, and filter retention.

The source README identifies sequential anonymized user IDs. They cannot be
joined to Steam review authors. The upstream scraper calls GetOwnedGames with
played free games included, copies the lifetime/recent fields, and substitutes
zero when the recent field is absent. Thus recent zero is no reported activity,
not proof of inactivity. The scraper also excludes empty/all-unplayed libraries;
public visibility and snowball sampling introduce additional selection bias.
The current upstream code corroborates the schema, but cannot prove precisely
which historical code revision produced every record.

Evidence: [dataset README](https://huggingface.co/datasets/steamgamerecommender/data_files_public/blob/d31fadbdcea69f26d3a3a6515607be1a23293303/README.md),
[scraper](https://github.com/noskcaj211/ml-projects-project/blob/e58e7ce57939ed0f221fe03be598eb753ac47e24/dataset/scrape/get_data.py#L67),
[API endpoint configuration](https://github.com/noskcaj211/ml-projects-project/blob/e58e7ce57939ed0f221fe03be598eb753ac47e24/dataset/scrape/constants.py),
and [Steam API client field documentation](https://neroblackstone.github.io/SteamWebAPIs.jl/stable/IPlayerService/).
The latter documents lifetime and two-week playtimes in **minutes**. No timestamp
is supplied for individual records; recent refers to each scrape's two-week
window and is not a current-time signal or shared temporal benchmark.

## Audit population and exclusions

| Quantity | Full-source result |
| --- | ---: |
| Raw ownership rows | 25,228,753 |
| Distinct syntactically valid user/application pairs | 24,182,699 |
| Redundant rows removed from nonconflicting exact duplicates | 1,041,930 |
| Conflicting pairs excluded | 4,027 |
| Raw rows belonging to those conflicts | 8,151 |
| Malformed ID/playtime rows excluded | 0 |
| Audited ownership pairs | 24,178,672 |
| Distinct declared users | 79,314 |
| Distinct source catalog applications | 34,088 |
| Audited ownerships missing user or catalog references | 0 |
| Source rows with recent > lifetime | 290 |
| Retained pairs whose recent channel is quarantined | 279 |

All partitions are combined. Keys are trimmed strings for users and positive
uint32-range decimal application IDs; numeric-looking user IDs are not cast to
floats. Exact normalized ownership duplicates collapse. A pair with differing
lifetime or recent observations is excluded entirely, because snapshot timestamps
cannot select a reliable observation. The audit never sums duplicate playtimes
or selects a maximum/first/last conflicting snapshot.

Lifetime/recent playtimes must be finite and nonnegative. Missing recent time is
allowed, stays unknown, and does not invalidate lifetime engagement. If known
recent time exceeds lifetime, lifetime remains usable and recent becomes unknown.
These exclusions are analytical; raw data stays unchanged. Extreme but valid
playtime values are reported, not capped or assumed fraudulent.

Dimensions include the union of declared IDs and observed valid pairs, including
zero-activity entries when present. Here every declared user has some engagement,
consistent with the scraper's selection rule; one catalog item has no accepted
ownership and 834 have no positive lifetime engagement. Known recent totals are
lower bounds for users with quarantined observations; a lower-bound zero must
not be interpreted as verified inactivity.

The raw-source audit satisfies the analytical prerequisite for Pass 2. It does
not claim that the earlier synthetic canonical parquet pipeline has been adapted
or that the four Pass 1 real-data parquet deliverables have been produced.

## Interaction definitions

| Concept | Initial rule and intended use |
| --- | --- |
| Observed ownership | A valid nonconflicting library pair, regardless of playtime |
| Positive / engaged interaction | Valid lifetime minutes > 0; engagement evidence, not an explicit like |
| Weak interaction | Owned with lifetime minutes = 0; preserve ownership and exclude from new-game recommendations |
| Strong engagement | No universal positive-label cutoff selected; descriptive duration bands only |
| Recent interest | Known recent minutes > 0; optional separate signal at scrape time |
| Candidate user | At least 5 distinct engaged games in the audited graph; sparse users remain available for later cold-start analysis |
| Candidate item | At least 5 distinct engaged users in that graph; other catalog items remain available for cold-start and coverage analysis |
| Excluded interaction | Malformed/blank keys, invalid application range, nonfinite/negative or missing lifetime, invalid nonmissing recent value, or conflicting pair observations |
| Excluded recent signal | Missing recent time or recent > lifetime; do not discard otherwise valid lifetime engagement |
| Unobserved pair | Unknown preference, not an observed negative |

Already-owned games, including never-played games, are excluded from deployment
recommendations. The separate held-out-library evaluation semantics will be
defined in Pass 3. No train/validation/test split or negative sampler is created
here. Ownership-only observations are never assigned true-negative labels.

The candidate cohorts are defined on full audited graph degrees. Their
intersection is one pass, not a k-core: an entity's remaining support can fall
below the original cutoff. Recheck eligibility under the later evaluation
protocol rather than claiming a final minimum after filtering. Do not reuse
full-snapshot popularity/support values as training-time features.

## Ownership versus engagement

Lifetime bands are configurable diagnostics, not preference labels. The first
four rows below are exclusive and exhaustive. Recent/unknown rows overlap them.

| Category | Minutes | Audited pairs |
| --- | --- | ---: |
| Owned, never played | 0 | 11,150,872 |
| Low playtime | >0 and <60 | 2,206,609 |
| Moderate playtime | >=60 and <600 | 8,521,786 |
| High playtime | >=600 | 2,299,405 |
| Recently played | known recent >0 | 189,334 |
| Unknown/quarantined recent | missing | 279 |

46.12% of ownerships have zero lifetime playtime. Treating every library entry as
positive preference would conflate a large weak-signal population with engagement.
There are 13,027,800 engaged pairs. Using >0 minutes retains short-game engagement;
a stronger universal cutoff would discard genuine short sessions without genre
or satisfaction evidence. The report also compares 1, 60, 300, and 600 minute
cutoffs, without selecting one as a universal definition of enjoyment.

User activity is strongly skewed: median owned/played games are 63/45, with
99th percentiles about 4,884/2,338. Median owners/players per item are 233/33.
Large totals can include idle time, concurrent activity, and long observation
windows; minutes are a confidence candidate, not a satisfaction score.
The notebook plots all seven requested activity distributions with zeros and
log1p axes, and shows exact population quantiles separately.

## Candidate strength functions

Let `p` be lifetime minutes and `r` known recent minutes. Functions are evaluated
as numerical signal candidates on the audited population; no ranking-quality
claim is possible before Pass 3 provides an evaluation framework.

| Candidate | Function | Observed implication |
| --- | --- | --- |
| A: ownership | `1` | Constant; treats unplayed library entries as strong as engaged entries |
| B: binary played | `1[p > 0]` | Separates engagement from weak ownership; mean 0.5388 |
| C: log playtime | `log1p(p)` | Median 2.6391, p99 9.6289; compresses a maximum of 5,368,950 lifetime minutes to 15.4961 |
| D: ownership + playtime | `alpha + beta * log1p(p)` | Adds a positive floor to unplayed ownership; floor must not redefine positive labels |
| E: lifetime + recent | `alpha + beta * log1p(p) + gamma * log1p(r)` | Can distinguish recent interest; unknown for 279 quarantined signals |

The report compares D with alpha 0.5 and 1 (beta 1), plus E with gamma 0.5 and 1
(alpha/beta 1). These are **illustrative sensitivity scenarios**, not permanent
coefficients. C and B leave unplayed strength zero; D/E retain an ownership floor.
E's scored denominator is shown separately, so missing recent time is never
implicitly replaced by zero. E with gamma 1 has a p99 of 11.3237 versus D's 10.6289,
but the same median 3.6391. Recent interest is sparse (about 0.783% of pairs), so
it stays optional rather than determining initial cohort eligibility.

The initial positive label is binary engagement. All A–E weighting alternatives
remain open for later controlled model comparisons. Scores are not persisted as
training features in this pass.

## Filtering sensitivity and provisional cohorts

Fractions below are relative to 24,178,672 audited ownership pairs and 13,027,800
engaged pairs. Thresholds are compared without permanently deleting source data.

| User minimum engaged games | Users retained | Ownerships retained | Engaged retained (%) |
| --- | ---: | ---: | ---: |
| 3 | 76,315 | 24,170,692 | 99.9645 |
| 5 | 73,084 | 24,152,597 | 99.8779 |
| 10 | 66,369 | 24,076,961 | 99.5236 |

| Item minimum users | Items with enough owners | Items with enough players | Owned pairs retained by player cutoff (%) | Engaged pairs retained by player cutoff (%) |
| --- | ---: | ---: | ---: | ---: |
| 5 | 33,597 | 27,215 | 99.0714 | 99.8940 |
| 10 | 32,890 | 24,022 | 97.8801 | 99.7294 |
| 25 | 29,651 | 18,764 | 92.9811 | 99.0784 |
| 50 | 25,765 | 14,979 | 87.2448 | 98.0601 |

The report/notebook include complete ownership and engagement counts for both
item bases, and all twelve joint user/player-threshold intersections. Choosing
the provisional 5/5 cohorts retains 73,084 users, 27,215 items, 23,928,075 owned
pairs (98.9636%), and 12,998,078 engaged pairs (99.7719%). One retained user and
one retained item fall below five positives after the one-pass intersection.

Five user positives provide room to investigate two held-out positives later,
without the user loss of the ten-game cutoff. Five item players is the smallest
tested engaged support and retains far more catalog breadth than fifty players
(27,215 versus 14,979 items). These are provisional experiment cohorts; final
training/evaluation eligibility and threshold selection belong to Pass 3 and later
comparisons. Long-tail/sparse observations remain preserved for cold-start work.

## Limitations and next pass

Anonymization prevents user review joins. Snapshot data lacks interaction dates;
the scrape window and publication date do not provide per-user event ordering.
Conflicting-pair exclusion may change the activity mix and should be revisited
only with additional provenance. Recent zeros conflate reported zero with the
scraper's absent-field default. API syntax/range does not independently establish
current Steam catalog existence or distinguish every application type.

DuckDB was added for bounded-memory joins/grouping across 25 million source rows;
it uses ignored temporary spill space and writes aggregate-only reports. Rebuild
with the recorded dependency versions for closest numerical reproduction;
floating-point means can differ in the last digits across parallel reductions.
Raw data and user-level previews remain excluded from Git. The executed notebook
and aggregate report contain no user-level rows or identifiers.

Next implement the ranking evaluation framework (Pass 3), keeping owned versus
engaged versus held-out observations distinct. Resolve the separate canonical
Pass 1 parquet interface before any downstream pipeline requires those files.
