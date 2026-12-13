"""Strict CSV ingestion; source semantics must be supplied rather than guessed.

Run with ``python -m steam_recommender.data.ingest_ownership --config PATH``.
Paths in the YAML manifest are relative to that manifest's directory.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from pathlib import Path
from typing import Any

import pandas as pd

from steam_recommender.data.schemas import (
    KEYS,
    SCHEMAS,
    SchemaError,
    validate_dataset,
    validate_table,
)
from steam_recommender.utils.config import load_yaml_config


def normalize_column(name: str) -> str:
    """Normalize whitespace, casing, and punctuation to snake case."""
    return re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")


def read_source(path: Path, columns: dict[str, str]) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Read CSV as strings, preserving IDs and rejecting ragged records."""
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle, strict=True)
        header = next(reader, None)
        if not header:
            raise SchemaError(f"{path.name}: missing CSV header")
        normalized = [normalize_column(c) for c in header]
        if any(not c for c in normalized) or len(set(normalized)) != len(normalized):
            raise SchemaError(f"{path.name}: empty or colliding normalized columns")
        rows = []
        for row in reader:
            if len(row) != len(header):
                raise SchemaError(
                    f"{path.name}: malformed CSV record ending at line {reader.line_num}"
                )
            rows.append(row)
    frame = pd.DataFrame(rows, columns=normalized, dtype="string")
    frame = frame.apply(lambda col: col.str.strip().replace("", pd.NA))
    mapping = {normalize_column(k): v for k, v in columns.items()}
    if len(mapping) != len(columns) or len(set(mapping.values())) != len(mapping):
        raise SchemaError(f"{path.name}: column mapping is ambiguous")
    if not set(mapping).issubset(normalized):
        missing = set(mapping) - set(normalized)
        raise SchemaError(f"{path.name}: missing mapped source columns {missing}")
    audit = {
        "file": path.name,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "source_columns": header,
        "normalized_columns": normalized,
        "column_mapping": mapping,
        "ignored_columns": [c for c in normalized if c not in mapping],
        "rows": len(frame),
        "null_counts": {c: int(v) for c, v in frame.isna().sum().items()},
    }
    return frame[list(mapping)].rename(columns=mapping), audit


def canonicalize(
    table: str, frame: pd.DataFrame, playtime_unit: str,
) -> tuple[pd.DataFrame, int]:
    """Type and deduplicate a mapped source, rejecting conflicting keys."""
    frame = frame.copy()
    schema = SCHEMAS[table]
    optional = {"games_source": {"name"}, "ownerships": {"playtime_recent"}}.get(table, set())
    missing = set(schema) - set(frame.columns)
    if missing - optional or set(frame.columns) - set(schema):
        raise SchemaError(f"{table}: invalid mapped columns {list(frame.columns)}")
    for column in missing:
        frame[column] = pd.NA
    frame = frame[list(schema)]
    for column, dtype in schema.items():
        values = frame[column].astype("string").str.strip().replace("", pd.NA)
        if column == "app_id":
            valid = values.str.fullmatch(r"[0-9]+").fillna(False)
            if not valid.all():
                raise SchemaError(f"{table}.app_id: missing or malformed integer")
            # Check range before conversion to prevent overflow and float rounding.
            parsed = [int(value) for value in values]
            if any(not 0 < value <= 2**32 - 1 for value in parsed):
                raise SchemaError(f"{table}.app_id: expected positive uint32 application ID")
            frame[column] = pd.Series(parsed, index=frame.index, dtype=dtype)
        elif column.startswith("playtime_"):
            if playtime_unit not in {"minutes", "hours"}:
                raise SchemaError("Explicit playtime_unit must be minutes or hours")
            try:
                frame[column] = pd.to_numeric(values, errors="raise").astype(dtype)
            except (ValueError, TypeError) as exc:
                raise SchemaError(f"{table}.{column}: malformed playtime") from exc
            if playtime_unit == "hours":
                frame[column] *= 60
        else:
            frame[column] = values.astype(dtype)
    original_count = len(frame)
    frame = frame.drop_duplicates().sort_values(KEYS[table]).reset_index(drop=True)
    validate_table(table, frame)
    return frame, original_count - len(frame)


def dataset_statistics(tables: dict[str, pd.DataFrame]) -> dict[str, Any]:
    """Reproducible counts on canonical ownerships, including zero-library users."""
    ownerships = tables["ownerships"]
    owned = ownerships.groupby("user_id").size()
    played = ownerships[ownerships.playtime_forever > 0].groupby("user_id").size()
    count = len(ownerships)
    zero = int(ownerships.playtime_forever.eq(0).sum())
    return {
        "rows": {name: len(frame) for name, frame in tables.items()},
        "users_with_at_least_2_owned_games": int((owned >= 2).sum()),
        "users_with_at_least_5_played_games": int((played >= 5).sum()),
        "users_with_at_least_10_played_games": int((played >= 10).sum()),
        "zero_playtime_ownerships": zero,
        "zero_playtime_fraction": zero / count if count else None,
        "missing_recent_playtime": int(ownerships.playtime_recent.isna().sum()),
    }


def ingest(config_path: str | Path, output_dir: str | Path | None = None) -> dict[str, Any]:
    """Validate a manifest's sources, then write four parquet tables and an audit.

    Only exact canonical duplicates are collapsed. Conflicting keys, invalid values,
    and orphan references fail the run before any outputs are written.
    """
    config_path = Path(config_path).resolve()
    config = load_yaml_config(config_path)
    sources = config.get("sources", {})
    if "ownerships" not in sources or set(sources) - set(SCHEMAS):
        raise SchemaError("sources must contain ownerships and only known table names")
    unit = config.get("playtime_unit")
    identity = config.get("user_id_kind")
    if unit not in {"minutes", "hours"}:
        raise SchemaError("Explicit playtime_unit must be minutes or hours")
    if identity not in {"unknown", "anonymized", "steam_id"}:
        raise SchemaError("user_id_kind must be unknown, anonymized, or steam_id")
    tables = {}
    audits = {}
    for table, spec in sources.items():
        path = (config_path.parent / spec["path"]).resolve()
        frame, audit = read_source(path, spec["columns"])
        tables[table], removed = canonicalize(table, frame, unit)
        audit["exact_duplicates_removed"] = removed
        audits[table] = audit
    if "friendships" not in tables:
        tables["friendships"] = pd.DataFrame({
            c: pd.Series(dtype=t) for c, t in SCHEMAS["friendships"].items()
        })
    if "users" not in tables:
        users = pd.concat([
            tables["ownerships"].user_id,
            tables["friendships"].user_id,
            tables["friendships"].friend_user_id,
        ]).drop_duplicates()
        tables["users"], _ = canonicalize("users", users.to_frame("user_id"), unit)
    if "games_source" not in tables:
        tables["games_source"], _ = canonicalize(
            "games_source", tables["ownerships"][["app_id"]].drop_duplicates(), unit,
        )
    validate_dataset(tables)
    report = {
        "schema_version": 1,
        "user_id_kind": identity,
        "user_id_evidence": config.get("user_id_evidence"),
        "source_playtime_unit": unit,
        "playtime_unit_evidence": config.get("playtime_unit_evidence"),
        "canonical_playtime_unit": "minutes",
        "app_id_validation": "positive uint32 syntax/range only; Steam existence unverified",
        "friendship_semantics": "directed edges; no reverse edges inferred",
        "sources": audits,
        "derived_tables": sorted(set(SCHEMAS) - set(sources)),
        "statistics": dataset_statistics(tables),
    }
    destination = (
        Path(output_dir).resolve() if output_dir is not None
        else (config_path.parent / config["output_dir"]).resolve()
    )
    # Prevent accidental replacement of any input file by generated outputs.
    outputs = {destination / f"{name}.parquet" for name in SCHEMAS}
    outputs.add(destination / "ingestion_report.json")
    inputs = {(config_path.parent / spec["path"]).resolve() for spec in sources.values()}
    if outputs & (inputs | {config_path}):
        raise SchemaError("Output paths overlap input files")
    destination.mkdir(parents=True, exist_ok=True)
    for name, frame in tables.items():
        frame.to_parquet(destination / f"{name}.parquet", index=False, engine="pyarrow")
    (destination / "ingestion_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8",
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    try:
        report = ingest(args.config, args.output_dir)
    except (SchemaError, OSError, csv.Error, KeyError, TypeError, ValueError) as exc:
        parser.exit(1, f"Ingestion failed: {exc}\n")
    print(json.dumps(report["statistics"], indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
