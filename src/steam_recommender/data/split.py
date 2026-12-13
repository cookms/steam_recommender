"""Deterministic per-user positive holdouts, with training-only item support."""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path

import duckdb

from steam_recommender.data.audit import audited_ownership_source, records
from steam_recommender.data.download import sha256_file, write_json

LOGGER = logging.getLogger(__name__)
SPLIT_KEYS = (
    "random_state", "validation_items", "test_items", "min_user_engaged",
    "min_train_engaged", "min_item_train_users",
)


def holdout_key(user_id: str, app_id: int, seed: int) -> str:
    """Stable SHA-256 ordering; independent of row order, partitions, and other users."""
    return hashlib.sha256(f"{seed}:{len(user_id)}:{user_id}:{app_id}".encode()).hexdigest()


def validate_settings(settings: dict) -> None:
    for key in SPLIT_KEYS:
        if type(settings[key]) is not int or (key != "random_state" and settings[key] < 1):
            raise ValueError(f"{key} must be an integer (positive for counts)")
    if settings["min_user_engaged"] < (
        settings["validation_items"] + settings["test_items"] + settings["min_train_engaged"]
    ):
        raise ValueError("User minimum must leave the required training positives after holdout")


def assign_splits(connection: duckdb.DuckDBPyConnection, settings: dict) -> dict:
    """Consume the audited ownership relation; create temp train/held-out tables.

    Ineligible users remain entirely in training, as do all unplayed ownerships.
    Holdouts are chosen before any training item-support cutoff. Unreachable
    targets are retained for honest evaluation rather than silently resampled.
    """
    validate_settings(settings)
    seed, validation, test, minimum, _, item_minimum = [settings[key] for key in SPLIT_KEYS]
    connection.execute(f"""
        CREATE TEMP TABLE held_out AS
        WITH ranked AS (
            SELECT uid, app_id, count(*) OVER (PARTITION BY uid) positive_count,
                row_number() OVER (PARTITION BY uid ORDER BY
                    sha256(concat('{seed}', ':', length(uid), ':', uid, ':', app_id)), app_id) r
            FROM ownership WHERE lifetime>0
        ) SELECT uid, app_id, CASE WHEN r<={validation} THEN 'validation' ELSE 'test' END stage
            FROM ranked WHERE positive_count>={minimum} AND r<={validation + test};
        CREATE TEMP VIEW partitioned AS
            SELECT o.*, coalesce(h.stage, 'train') stage
            FROM ownership o LEFT JOIN held_out h USING(uid, app_id);
        CREATE TEMP TABLE training_catalog AS
            SELECT app_id, count(*) support FROM partitioned
            WHERE stage='train' AND lifetime>0 GROUP BY app_id HAVING count(*)>={item_minimum};
    """)
    counts = records(connection, """
        SELECT count(*) observed_owned, count(*) FILTER (WHERE lifetime>0) observed_engaged,
            count(*) FILTER (WHERE stage='train') train_owned,
            count(*) FILTER (WHERE stage='train' AND lifetime>0) train_engaged,
            count(*) FILTER (WHERE stage='validation') validation_positives,
            count(*) FILTER (WHERE stage='test') test_positives,
            (SELECT count(DISTINCT uid) FROM held_out) eligible_users,
            (SELECT count(*) FROM training_catalog) training_catalog_items
        FROM partitioned
    """)[0]
    counts["targets_outside_training_catalog"] = records(connection, """
        SELECT stage, count(*) targets FROM held_out h
        WHERE NOT EXISTS(SELECT 1 FROM training_catalog c WHERE c.app_id=h.app_id)
        GROUP BY stage ORDER BY stage
    """)
    counts["training_users_below_catalog_positive_minimum"] = connection.execute(f"""
        SELECT count(*) FROM (
            SELECT uid FROM partitioned p WHERE stage='train' AND uid IN (SELECT uid FROM held_out)
            GROUP BY uid HAVING count(*) FILTER (WHERE lifetime>0 AND app_id IN
                (SELECT app_id FROM training_catalog)) < {settings['min_train_engaged']}
        )
    """).fetchone()[0]
    # Fail before writing files if any stage leaks, loses ownerships, or holds out weak records.
    violations = connection.execute(f"""
        SELECT count(*) FROM (
            SELECT uid FROM partitioned GROUP BY uid HAVING
                (count(*) FILTER(WHERE stage<>'train')>0 AND (
                    count(*) FILTER(WHERE stage='validation')<>{validation}
                    OR count(*) FILTER(WHERE stage='test')<>{test}
                    OR count(*) FILTER(WHERE stage='train' AND lifetime>0)
                        <{settings['min_train_engaged']}))
        )
    """).fetchone()[0]
    if violations or connection.execute(
        "SELECT count(*) FROM partitioned WHERE stage<>'train' AND lifetime<=0",
    ).fetchone()[0]:
        raise ValueError("Split invariants failed")
    if counts["train_owned"] + counts["validation_positives"] + counts["test_positives"] != (
        counts["observed_owned"]
    ):
        raise ValueError("Split lost or duplicated ownership pairs")
    return counts


def prepare_evaluation_data(
    raw_dir: Path, destination: Path, settings: dict,
    memory_limit: str = "2GB", require_manifest: bool = True,
) -> dict:
    """Write split-specific parquet artifacts plus a provenance/hash manifest.

    These are evaluation datasets, not the four separate Pass 1 source tables.
    User-level outputs belong in ignored data/processed, never in tracked reports.
    """
    validate_settings(settings)
    raw_dir, destination = Path(raw_dir).resolve(), Path(destination).resolve()
    if raw_dir == destination or raw_dir in destination.parents or destination in raw_dir.parents:
        raise ValueError("Split outputs must be separate from raw data")
    with audited_ownership_source(raw_dir, memory_limit, require_manifest) as (
        connection, provenance, quality,
    ):
        LOGGER.info("Assigning deterministic engaged holdouts and training-only item support")
        counts = assign_splits(connection, settings)
        destination.mkdir(parents=True, exist_ok=True)
        manifest_path = destination / "split_manifest.json"
        # A failed rebuild must not leave an old completion manifest over partial new files.
        manifest_path.unlink(missing_ok=True)
        artifacts = {}
        for stage in ("train", "validation", "test"):
            path = destination / f"{stage}.parquet"
            connection.sql(f"""
                SELECT uid user_id, app_id, lifetime playtime_forever, recent playtime_recent
                FROM partitioned WHERE stage='{stage}' ORDER BY uid, app_id
            """).write_parquet(str(path), compression="zstd")
            artifacts[path.name] = {"sha256": sha256_file(path), "size_bytes": path.stat().st_size}
        path = destination / "training_catalog.parquet"
        connection.sql("SELECT * FROM training_catalog ORDER BY app_id").write_parquet(
            str(path), compression="zstd",
        )
        artifacts[path.name] = {"sha256": sha256_file(path), "size_bytes": path.stat().st_size}
    manifest = {
        "schema_version": 1, "provenance": provenance, "source_quality": quality,
        "split_settings": {key: settings[key] for key in SPLIT_KEYS}, "counts": counts,
        "algorithm": "sha256(seed:len(user_id):user_id:app_id), ascending digest then app_id",
        "protocol": "frozen train; distinct validation/test labels; train-owned exclusions",
        "item_support": "distinct training engaged users; no held-out or full-audit popularity",
        "files": artifacts, "duckdb_version": duckdb.__version__,
    }
    write_json(manifest_path, manifest)
    LOGGER.info("Saved evaluation split: %s", counts)
    return manifest
