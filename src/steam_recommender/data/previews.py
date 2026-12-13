"""Bounded-memory CSV previews and explicitly scoped preliminary schema reports."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import math
import random
import re
import sys
from pathlib import Path

from steam_recommender.data.download import MANIFEST, sha256_file, write_json
from steam_recommender.utils.config import load_yaml_config
from steam_recommender.utils.logging import configure_logging
from steam_recommender.utils.paths import project_path

LOGGER = logging.getLogger(__name__)


def inferred_type(values: list[str]) -> str:
    """Heuristic lexical type on nonempty sampled strings; never coerce CSV data."""
    values = [value for value in values if value.strip()]
    if not values:
        return "unknown (all sampled values missing)"
    if all(re.fullmatch(r"[+-]?\d+", value) for value in values):
        return "integer-like string"
    try:
        if all(math.isfinite(float(value)) for value in values):
            return "number-like string"
    except ValueError:
        pass
    if all(value.lower() in {"true", "false"} for value in values):
        return "boolean-like string"
    return "string"


def preview_csv(
    source: Path, destination: Path, rows_per_file: int = 1000,
    method: str = "first", seed: int = 42,
) -> dict:
    """Scan once for full counts; retain only N rows, with reservoir random sampling.

    Random samples are uniform without replacement and written in source order.
    Both modes scan the complete file to report exact row and missing-value counts.
    Missing means empty or whitespace-only; literal NA/null strings are retained.
    """
    if rows_per_file < 1 or method not in {"first", "random"}:
        raise ValueError("rows_per_file must be positive and method must be first or random")
    if source.resolve() == destination.resolve():
        raise ValueError("Preview cannot overwrite raw source")
    csv.field_size_limit(min(sys.maxsize, 2**31 - 1))
    rng = random.Random(seed)
    sample = []
    total = 0
    with source.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle, strict=True)
        columns = next(reader, None)
        if not columns or len(set(columns)) != len(columns):
            raise ValueError(f"{source}: missing or duplicate CSV headers")
        missing = [0] * len(columns)
        for index, row in enumerate(reader):
            if len(row) != len(columns):
                raise ValueError(f"{source}: ragged record ending at line {reader.line_num}")
            total += 1
            for column, value in enumerate(row):
                missing[column] += not value.strip()
            if len(sample) < rows_per_file:
                sample.append((index, row))
            elif method == "random":
                candidate = rng.randrange(total)
                if candidate < rows_per_file:
                    sample[candidate] = (index, row)
            if total % 1_000_000 == 0:
                LOGGER.info("%s: scanned %s rows", source.name, f"{total:,}")
    sample.sort(key=lambda item: item[0])
    rows = [row for _, row in sample]
    fields = []
    for index, name in enumerate(columns):
        values = [row[index] for row in rows]
        examples = list(dict.fromkeys(value for value in values if value.strip()))[:3]
        fields.append({
            "name": name, "inferred_type": inferred_type(values),
            "missing_count": sum(not value.strip() for value in values),
            "examples": [value[:200] for value in examples],
            "examples_truncated_at_characters": 200,
        })
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(columns)
        writer.writerows(rows)
    temporary.replace(destination)
    return {
        "source_sha256": sha256_file(source),
        "columns": columns,
        "full_file_statistics": {
            "scope": "entire source CSV; header excluded", "row_count": total,
            "missing_counts": dict(zip(columns, missing, strict=True)),
        },
        "sample_statistics": {
            "scope": "selected sample only; types are lexical hints, not canonical schema",
            "row_count": len(rows), "columns": fields,
        },
    }


def generate_samples(
    raw_dir: Path, output_dir: Path, rows_per_file: int = 1000,
    method: str = "first", seed: int = 42, partitions: list[str] | None = None,
) -> dict:
    raw_dir, output_dir = Path(raw_dir).resolve(), Path(output_dir).resolve()
    partitions = [str(partition) for partition in partitions or []]
    if raw_dir == output_dir or raw_dir in output_dir.parents or output_dir in raw_dir.parents:
        raise ValueError("Raw and preview directories must be separate, non-nested directories")
    if rows_per_file < 1 or method not in {"first", "random"}:
        raise ValueError("rows_per_file must be positive and method must be first or random")
    files = sorted(raw_dir.rglob("*.csv"))
    files = [path for path in files if ".cache" not in path.relative_to(raw_dir).parts]
    available = {path.relative_to(raw_dir).parts[0] for path in files}
    if partitions and set(partitions) - available:
        raise ValueError(f"Unknown/missing partitions: {sorted(set(partitions) - available)}")
    if partitions:
        files = [path for path in files if path.relative_to(raw_dir).parts[0] in partitions]
    if not files:
        raise ValueError(f"No source CSV files in {raw_dir}; run scripts/download_data.py first")
    manifest_path = raw_dir / MANIFEST
    manifest = (
        json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    )
    records = {item["path"]: item for item in manifest.get("files", [])}
    reports = {}
    for number, source in enumerate(files, start=1):
        relative = source.relative_to(raw_dir)
        name = relative.as_posix()
        LOGGER.info("[%d/%d] Sampling %s (%s)", number, len(files), name, method)
        # Stable per-path seeds avoid dependence on discovery order or partition selection.
        file_seed = int.from_bytes(hashlib.sha256(f"{seed}:{name}".encode()).digest(), "big")
        report = preview_csv(source, output_dir / relative, rows_per_file, method, file_seed)
        if name in records and report["source_sha256"] != records[name]["sha256"]:
            raise ValueError(f"Raw file differs from download manifest: {name}")
        report["download_manifest_verified"] = name in records
        reports[name] = report
    result = {
        "dataset": {"repo_id": manifest.get("repo_id"), "revision": manifest.get("revision")},
        "method": method, "seed": seed, "rows_requested_per_file": rows_per_file,
        "missing_definition": "empty or whitespace-only string; NA/null literals remain strings",
        "purpose": "schema inspection only; not relationally consistent or suitable for training",
        "files": reports,
    }
    write_json(output_dir / "schema_report.json", result)
    LOGGER.info("Wrote %d previews and %s", len(reports), output_dir / "schema_report.json")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=project_path("configs/data.yaml"))
    parser.add_argument("--raw-dir", type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--rows", type=int)
    parser.add_argument("--method", choices=["first", "random"])
    parser.add_argument("--seed", type=int)
    parser.add_argument("--partitions", nargs="+")
    args = parser.parse_args()
    configure_logging()
    try:
        config = load_yaml_config(args.config)
        sampling = config["sampling"]
        generate_samples(
            args.raw_dir or project_path(config["dataset"]["raw_dir"]),
            args.output_dir or project_path(sampling["output_dir"]),
            args.rows if args.rows is not None else sampling["rows_per_file"],
            args.method or sampling["method"],
            args.seed if args.seed is not None else sampling["seed"],
            args.partitions or sampling["partitions"],
        )
    except Exception as exc:
        LOGGER.error("Sample generation failed: %s", exc)
        parser.exit(1)


if __name__ == "__main__":
    main()
