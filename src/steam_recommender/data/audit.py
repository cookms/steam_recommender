"""Full-source audit and exploratory interaction semantics, without training data.

DuckDB executes joins and exact pair deduplication with a configurable memory
limit and temporary spill space. Only anonymous aggregate reports leave the
temporary database. Original source CSVs are never modified.
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import duckdb
import numpy as np

from steam_recommender.data.download import MANIFEST, sha256_file, write_json
from steam_recommender.utils.config import load_yaml_config
from steam_recommender.utils.logging import configure_logging
from steam_recommender.utils.paths import project_path

LOGGER = logging.getLogger(__name__)
HEADERS = {
    "users.csv": ["id"],
    "games.csv": ["id", "name", "numReviews", "avgReviewScore", "price", "genres", "tags",
                  "description", "numFollowers"],
    "users_games.csv": ["user_id", "game_id", "playtime_2weeks", "playtime_forever"],
    "friends.csv": ["user1", "user2"],
}


def records(connection, query: str) -> list[dict]:
    result = connection.execute(query)
    columns = [field[0] for field in result.description]
    return [dict(zip(columns, row, strict=True)) for row in result.fetchall()]


def distribution(values: np.ndarray) -> dict:
    """Exact quantiles and log1p histogram, including zero-activity entities."""
    values = np.asarray(values, dtype=float)
    if len(values) == 0:
        return {"count": 0, "zero_count": 0, "quantiles": {}, "histogram": None}
    transformed = np.log1p(values)
    counts, edges = np.histogram(transformed, bins=40, range=(0, max(1, transformed.max())))
    return {
        "count": len(values), "zero_count": int((values == 0).sum()),
        "mean": float(values.mean()),
        "quantiles": dict(zip(
            ["min", "p25", "p50", "p75", "p90", "p95", "p99", "max"],
            np.quantile(values, [0, .25, .5, .75, .9, .95, .99, 1]).tolist(), strict=True,
        )),
        "histogram": {"axis": "log1p(value)", "counts": counts.tolist(),
                      "edges": edges.tolist()},
    }


def _load_sources(connection, raw_dir: Path, require_manifest: bool) -> dict:
    manifest_path = raw_dir / MANIFEST
    if require_manifest and not manifest_path.is_file():
        raise ValueError("Download manifest required; download the source snapshot first")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if (
        manifest_path.exists()
    ) else {}
    expected = {entry["path"]: entry for entry in manifest.get("files", [])}
    fingerprints = {}
    paths_by_name = {}
    partition_sets = []
    for name, header in HEADERS.items():
        paths = sorted(raw_dir.glob(f"*/{name}"))
        if not paths:
            raise ValueError(f"Missing source files: {name}")
        partition_sets.append({path.parent.name for path in paths})
        for path in paths:
            relative = path.relative_to(raw_dir).as_posix()
            digest = sha256_file(path)
            if require_manifest and (
                relative not in expected or expected[relative]["sha256"] != digest
            ):
                raise ValueError(f"Source differs from manifest: {relative}")
            fingerprints[relative] = digest
            relation = connection.read_csv(str(path), header=True, all_varchar=True)
            if relation.columns != header:
                raise ValueError(f"Unexpected source schema in {relative}: {relation.columns}")
        paths_by_name[name] = [str(path) for path in paths]
    if any(partitions != partition_sets[0] for partitions in partition_sets):
        raise ValueError("Every selected partition must contain all four source CSVs")
    if require_manifest:
        expected_csvs = {name for name in expected if name.endswith(".csv")}
        if expected_csvs != set(fingerprints):
            raise ValueError("Local source files do not match the completed download manifest")
    for name, table in [
        ("users.csv", "source_users"), ("games.csv", "source_games"),
        ("users_games.csv", "source_ownerships"), ("friends.csv", "source_friends"),
    ]:
        connection.read_csv(paths_by_name[name], header=True, all_varchar=True).create_view(table)
    return {"repo_id": manifest.get("repo_id"), "revision": manifest.get("revision"),
            "source_sha256": fingerprints, "partitions": sorted(partition_sets[0]),
            "manifest_verified": require_manifest}


def _prepare(connection) -> dict:
    LOGGER.info("Checking source keys/playtimes and resolving ownership pairs")
    connection.execute("""
        CREATE TEMP TABLE typed AS SELECT
            trim(user_id) uid, try_cast(game_id AS BIGINT) app_id,
            try_cast(playtime_forever AS DOUBLE) lifetime,
            try_cast(playtime_2weeks AS DOUBLE) recent,
            coalesce(regexp_full_match(trim(game_id), '[0-9]+'), false) app_syntax,
            playtime_2weeks IS NULL OR trim(playtime_2weeks) = '' recent_missing
        FROM source_ownerships
    """)
    valid = """uid IS NOT NULL AND uid <> '' AND app_syntax
        AND app_id BETWEEN 1 AND 4294967295
        AND lifetime IS NOT NULL AND isfinite(lifetime) AND lifetime >= 0
        AND (recent_missing OR (recent IS NOT NULL AND isfinite(recent) AND recent >= 0))"""
    quality = records(connection, f"""
        SELECT count(*) source_ownership_rows,
            count(*) FILTER (WHERE NOT coalesce(({valid}), false)) invalid_rows_excluded,
            count(*) FILTER (WHERE recent > lifetime) source_recent_exceeds_lifetime,
            count(*) FILTER (WHERE recent_missing) source_missing_recent
        FROM typed
    """)[0]
    connection.execute(f"""
        CREATE TEMP TABLE pairs AS SELECT uid, app_id, count(*) source_rows,
            count(DISTINCT (lifetime, recent)) versions,
            min(lifetime) lifetime, max(recent) recent
        FROM typed WHERE {valid} GROUP BY uid, app_id
    """)
    quality.update(records(connection, """
        SELECT count(*) distinct_valid_pairs,
            count(*) FILTER (WHERE versions > 1) conflicting_pairs_excluded,
            coalesce(sum(source_rows) FILTER (WHERE versions > 1), 0)::BIGINT conflicting_rows,
            coalesce(sum(source_rows - 1) FILTER (WHERE versions = 1), 0)::BIGINT
                exact_duplicate_rows_removed
        FROM pairs
    """)[0])
    connection.execute("""
        CREATE TEMP TABLE ownership AS SELECT uid, app_id, lifetime,
            CASE WHEN recent > lifetime THEN NULL ELSE recent END recent
        FROM pairs WHERE versions = 1;
        CREATE TEMP TABLE declared_users AS
            SELECT DISTINCT trim(id) uid FROM source_users WHERE id IS NOT NULL AND trim(id) <> '';
        CREATE TEMP TABLE catalog AS SELECT DISTINCT try_cast(id AS BIGINT) app_id
            FROM source_games WHERE regexp_full_match(trim(id), '[0-9]+')
            AND try_cast(id AS BIGINT) BETWEEN 1 AND 4294967295;
        CREATE TEMP TABLE user_activity AS
            SELECT uid, count(o.app_id) owned_games,
                count(o.app_id) FILTER (WHERE lifetime > 0) played,
                coalesce(sum(lifetime), 0) lifetime, coalesce(sum(recent), 0) recent,
                count(o.app_id) FILTER (WHERE recent IS NULL) missing_recent
            FROM (SELECT uid FROM declared_users UNION SELECT uid FROM ownership) u
            LEFT JOIN ownership o USING(uid) GROUP BY uid;
        CREATE TEMP TABLE item_activity AS
            SELECT app_id, count(o.uid) owners, count(o.uid) FILTER (WHERE lifetime > 0) players,
                coalesce(sum(lifetime), 0) lifetime
            FROM (SELECT app_id FROM catalog UNION SELECT app_id FROM ownership) i
            LEFT JOIN ownership o USING(app_id) GROUP BY app_id;
    """)
    quality.update(records(connection, """
        SELECT count(*) audited_ownership_pairs,
            count(*) FILTER (WHERE recent IS NULL) audited_missing_recent,
            count(*) FILTER (WHERE NOT EXISTS
                (SELECT 1 FROM declared_users u WHERE u.uid=o.uid)) ownerships_without_user,
            count(*) FILTER (WHERE NOT EXISTS
                (SELECT 1 FROM catalog g WHERE g.app_id=o.app_id)) ownerships_without_metadata
        FROM ownership o
    """)[0])
    quality.update(records(connection, """
        SELECT (SELECT count(*) FROM source_users) source_user_rows,
            (SELECT count(*) FROM declared_users) distinct_declared_users,
            (SELECT count(*) FROM source_games) source_game_rows,
            (SELECT count(*) FROM catalog) distinct_catalog_ids,
            (SELECT count(*) FROM user_activity WHERE missing_recent > 0)
                users_with_incomplete_recent_totals,
            (SELECT count(*) FROM pairs WHERE versions=1 AND recent>lifetime)
                recent_only_signals_quarantined
    """)[0])
    return quality


def _strengths(connection, scenarios: list[dict]) -> list[dict]:
    candidates = [("A_ownership", "1.0"), ("B_played", "(lifetime>0)::DOUBLE"),
                  ("C_log_minutes", "ln(1+lifetime)")]
    for scenario in scenarios:
        alpha, beta, gamma = [float(scenario[key]) for key in ("alpha", "beta", "gamma")]
        if not all(math.isfinite(x) and x >= 0 for x in (alpha, beta, gamma)):
            raise ValueError("Exploratory coefficients must be finite and nonnegative")
        label = f"{'E' if gamma else 'D'}_a{alpha}_b{beta}_g{gamma}"
        # E excludes unknown/quarantined recent signals; no unknown-to-zero imputation.
        expression = f"{alpha}+{beta}*ln(1+lifetime)"
        if gamma:
            expression += f"+{gamma}*ln(1+recent)"
        candidates.append((label, expression))
    result = []
    for label, expression in candidates:
        row = records(connection, f"""
            SELECT count(*) population_pairs, count(score) scored_pairs,
                count(*) FILTER (WHERE score IS NULL) unknown_pairs,
                count(*) FILTER (WHERE score=0) zero_strength_pairs,
                avg(score) mean, min(score) minimum, max(score) maximum,
                quantile_cont(score, .5) p50, quantile_cont(score, .9) p90,
                quantile_cont(score, .99) p99
            FROM (SELECT ({expression})::DOUBLE score FROM ownership)
        """)[0]
        result.append({"candidate": label, **row})
    return result


def _retention(connection, user_minimums: list[int], item_minimums: list[int]) -> dict:
    if any(type(value) is not int or value < 1 for value in user_minimums + item_minimums):
        raise ValueError("Minimums must be positive integers")
    result = {"user_thresholds": [], "item_thresholds": [], "joint_thresholds": []}
    for minimum in user_minimums:
        result["user_thresholds"].append({"minimum_played_games": minimum, **records(
            connection, f"""SELECT count(*) retained_users,
                sum(owned_games)::BIGINT retained_ownerships, sum(played)::BIGINT retained_engaged
                FROM user_activity WHERE played >= {minimum}""",
        )[0]})
    for basis in ("owners", "players"):
        for minimum in item_minimums:
            result["item_thresholds"].append({"basis": basis, "minimum_users": minimum, **records(
                connection, f"""SELECT count(*) retained_items,
                    sum(owners)::BIGINT retained_ownerships, sum(players)::BIGINT retained_engaged
                    FROM item_activity WHERE {basis}>={minimum}""",
            )[0]})
    for users in user_minimums:
        for items in item_minimums:
            row = records(connection, f"""
                WITH kept AS (
                    SELECT o.* FROM ownership o JOIN user_activity u USING(uid)
                    JOIN item_activity i USING(app_id)
                    WHERE u.played>={users} AND i.players>={items}
                ) SELECT count(*) retained_ownerships,
                    count(*) FILTER (WHERE lifetime>0) retained_engaged,
                    count(DISTINCT uid) retained_users, count(DISTINCT app_id) retained_items,
                    (SELECT count(*) FROM (SELECT uid FROM kept GROUP BY uid
                        HAVING count(*) FILTER (WHERE lifetime>0)<{users})) users_below_min_after,
                    (SELECT count(*) FROM (SELECT app_id FROM kept GROUP BY app_id
                        HAVING count(*) FILTER (WHERE lifetime>0)<{items})) items_below_min_after
                FROM kept
            """)[0]
            result["joint_thresholds"].append({"minimum_played_games": users,
                                               "minimum_players": items, **row})
    total = connection.execute("SELECT count(*) FROM ownership").fetchone()[0]
    engaged = connection.execute("SELECT count(*) FROM ownership WHERE lifetime>0").fetchone()[0]
    for group in result.values():
        for row in group:
            row["retained_ownerships"] = row["retained_ownerships"] or 0
            row["retained_engaged"] = row["retained_engaged"] or 0
            row["ownership_fraction"] = row["retained_ownerships"] / total if total else None
            row["engaged_fraction"] = row["retained_engaged"] / engaged if engaged else None
    return result


@contextmanager
def audited_ownership_source(
    raw_dir: Path, memory_limit: str = "2GB", require_manifest: bool = True,
) -> Iterator[tuple]:
    """Yield the audited typed ownership relation, provenance, and quality counts.

    Shared source boundary for audit and evaluation; no canonical files assumed.
    Ownership columns are uid:string, app_id:int64, lifetime/recent:float minutes.
    The temporary connection and spill files live only inside this context.
    """
    spill_parent = project_path("data/interim")
    spill_parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="audit-", dir=spill_parent) as spill:
        with duckdb.connect(config={"memory_limit": memory_limit, "temp_directory": spill,
                                    "threads": 4}) as connection:
            provenance = _load_sources(connection, Path(raw_dir).resolve(), require_manifest)
            quality = _prepare(connection)
            yield connection, provenance, quality


def audit_dataset(
    raw_dir: Path, output_dir: Path, settings: dict, require_manifest: bool = True,
) -> dict:
    """Audit all supplied partitions; persist aggregate JSON only, with no user IDs."""
    raw_dir, output_dir = Path(raw_dir).resolve(), Path(output_dir).resolve()
    if raw_dir == output_dir or raw_dir in output_dir.parents or output_dir in raw_dir.parents:
        raise ValueError("Audit outputs must be separate from raw source directories")
    low, high = settings["low_playtime_minutes"], settings["high_playtime_minutes"]
    if not (0 < low < high) or not all(math.isfinite(x) for x in (low, high)):
        raise ValueError("Descriptive playtime bins require 0 < low < high")
    with audited_ownership_source(
        raw_dir, settings.get("memory_limit", "2GB"), require_manifest,
    ) as (connection, provenance, quality):
        LOGGER.info("Computing activity distributions and engagement bands")
        activities = {}
        for table, columns in [
            ("user_activity", ["owned_games", "played", "lifetime", "recent"]),
            ("item_activity", ["owners", "players", "lifetime"]),
        ]:
            values = connection.execute(f"SELECT {','.join(columns)} FROM {table}").fetchnumpy()
            for column in columns:
                activities[f"{table}.{column}"] = distribution(values[column])
        engagement = records(connection, f"""
            SELECT count(*) total_owned,
                count(*) FILTER (WHERE lifetime=0) never_played,
                count(*) FILTER (WHERE lifetime>0 AND lifetime<{low}) low_playtime,
                count(*) FILTER (WHERE lifetime>={low} AND lifetime<{high}) moderate_playtime,
                count(*) FILTER (WHERE lifetime>={high}) high_playtime,
                count(*) FILTER (WHERE recent>0) recently_played,
                count(*) FILTER (WHERE recent IS NULL) unknown_recent
            FROM ownership
        """)[0]
        duration_thresholds = records(connection, """
            SELECT threshold_minutes,
                count(*) FILTER (WHERE lifetime >= threshold_minutes) engaged_pairs
            FROM ownership CROSS JOIN (VALUES (1), (60), (300), (600)) t(threshold_minutes)
            GROUP BY threshold_minutes ORDER BY threshold_minutes
        """)
        strengths = _strengths(connection, settings["coefficient_scenarios"])
        LOGGER.info("Comparing user and item minimums (one-pass intersections)")
        retention = _retention(connection, settings["user_minimums"], settings["item_minimums"])
        result = {"schema_version": 1, "provenance": provenance, "settings": settings,
                  "software": {"duckdb": duckdb.__version__, "numpy": np.__version__},
                  "quality": quality, "activity": activities, "engagement": engagement,
                  "duration_thresholds": duration_thresholds,
                  "strength_candidates": strengths, "retention": retention,
                  "semantics": {
                      "unit": "minutes", "played": "lifetime > 0",
                      "recent": "last two weeks at scrape time; zero may be source default",
                      "conflicts": "exclude entire pair; no timestamp to resolve snapshots",
                      "recent_anomaly": "keep lifetime; null recent if recent > lifetime",
                      "recent_user_totals": "sum known values only; lower bounds if incomplete",
                      "retention": "one-pass using full audited graph degrees, not k-core",
                  }}
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json(output_dir / "audit_summary.json", result)
    LOGGER.info("Saved full-population aggregate audit to %s", output_dir)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=project_path("configs/data.yaml"))
    args = parser.parse_args()
    configure_logging()
    config = load_yaml_config(args.config)
    audit_dataset(project_path(config["dataset"]["raw_dir"]),
                  project_path(config["audit"]["output_dir"]), config["audit"])


if __name__ == "__main__":
    main()
