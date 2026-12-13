"""Reproducible dummy benchmark on source-backed or synthetic evaluation splits."""

from __future__ import annotations

import argparse
import csv
import json
import logging
import tempfile
from pathlib import Path

import duckdb

from steam_recommender.data.download import sha256_file, write_json
from steam_recommender.data.split import prepare_evaluation_data
from steam_recommender.evaluation.evaluator import CatalogOrderDummy, EvaluationCase, evaluate
from steam_recommender.utils.config import load_yaml_config
from steam_recommender.utils.logging import configure_logging
from steam_recommender.utils.paths import project_path

LOGGER = logging.getLogger(__name__)


def evaluation_cases(connection, dataset_dir: Path, stage: str):
    """Stream one user's training ownership at a time; never expose other labels."""
    if stage not in {"validation", "test"}:
        raise ValueError("Evaluation stage must be validation or test")
    # Labels are small: by default one per ~73k eligible users. Histories stay streamed.
    labels = connection.read_parquet(str(dataset_dir / f"{stage}.parquet")).project(
        "user_id, app_id",
    ).fetchall()
    truth = {}
    for user, app_id in labels:
        truth.setdefault(user, set()).add(app_id)
    connection.read_parquet(str(dataset_dir / "train.parquet")).create_view(
        "evaluation_train", replace=True,
    )
    connection.read_parquet(str(dataset_dir / f"{stage}.parquet")).create_view(
        "evaluation_truth", replace=True,
    )
    cursor = connection.execute("""
        SELECT t.user_id, list(t.app_id ORDER BY t.app_id) train_owned
        FROM evaluation_train t WHERE t.user_id IN (SELECT user_id FROM evaluation_truth)
        GROUP BY t.user_id ORDER BY t.user_id
    """)
    yielded = 0
    while batch := cursor.fetchmany(128):
        for user, owned in batch:
            yielded += 1
            yield EvaluationCase(user, frozenset(truth[user]), frozenset(owned))
    if yielded != len(truth):
        raise ValueError("Some held-out users lack a training history")


def verify_split(dataset_dir: Path) -> dict:
    """Verify the completed split before fitting or evaluating any model."""
    manifest_path = dataset_dir / "split_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_names = {"train.parquet", "validation.parquet", "test.parquet",
                      "training_catalog.parquet"}
    if set(manifest["files"]) != expected_names:
        raise ValueError("Unexpected or missing split artifacts in manifest")
    for name, record in manifest["files"].items():
        if sha256_file(dataset_dir / name) != record["sha256"]:
            raise ValueError(f"Split artifact differs from manifest: {name}")
    return manifest


def benchmark_split(dataset_dir: Path, output_dir: Path, k_values: list[int]) -> dict:
    """Verify split artifact hashes, evaluate both frozen stages, save JSON/CSV."""
    dataset_dir, output_dir = Path(dataset_dir).resolve(), Path(output_dir).resolve()
    if dataset_dir == output_dir or dataset_dir in output_dir.parents:
        raise ValueError("Aggregate metrics must be separate from user-level split artifacts")
    manifest = verify_split(dataset_dir)
    manifest_path = dataset_dir / "split_manifest.json"
    spill_parent = project_path("data/interim")
    spill_parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="evaluation-", dir=spill_parent) as spill:
        with duckdb.connect(config={"memory_limit": "2GB", "threads": 4,
                                    "temp_directory": spill}) as connection:
            catalog = frozenset(
                row[0] for row in connection.read_parquet(
                    str(dataset_dir / "training_catalog.parquet"),
                ).project("app_id").fetchall()
            )
            recommender = CatalogOrderDummy(catalog)
            stages = {}
            for stage in ("validation", "test"):
                LOGGER.info("Evaluating %s against %d training-supported items",
                            stage, len(catalog))
                stages[stage] = evaluate(
                    recommender, evaluation_cases(connection, dataset_dir, stage),
                    catalog, k_values,
                )
    result = {
        "schema_version": 1, "recommender": "catalog_order_dummy",
        "description": "Ascending app ID; no fitted parameters, no popularity signal",
        "protocol": "held_out_library", "candidate_mode": "full training-supported catalog",
        "training_refit_for_test": False,
        "split_manifest_sha256": sha256_file(manifest_path),
        "source_provenance": manifest["provenance"], "source_quality": manifest["source_quality"],
        "split_settings": manifest["split_settings"], "split_counts": manifest["counts"],
        "catalog_items": len(catalog), "stages": stages,
        "metric_conventions": {
            "averaging": "macro over every eligible user, including unreachable targets",
            "precision": "hits/K, including short rankings",
            "recall": "hits/all held-out positives for that user and stage",
            "ndcg": "binary gains, log2 discounts, ideal length min(K, relevant count)",
            "map": "mean per-user AP; AP denominator min(K, relevant count)",
            "empty_population": "undefined (null); per-user empty truth is invalid",
            "unjudged": "non-hits for retrieval metrics, not explicit negative labels",
        },
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    # JSON is the completion artifact; invalidate it before replacing the CSV companion.
    json_path = output_dir / "catalog_order_dummy.json"
    json_path.unlink(missing_ok=True)
    csv_path = output_dir / "catalog_order_dummy.csv"
    temporary = csv_path.with_suffix(".csv.tmp")
    fields = ["stage", "k", "users", "precision", "recall", "hit_rate", "ndcg", "map"]
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for stage, summary in stages.items():
            for k, metrics in summary["metrics"].items():
                writer.writerow({"stage": stage, "k": k, "users": summary["users"], **metrics})
    temporary.replace(csv_path)
    write_json(json_path, result)
    LOGGER.info("Saved aggregate dummy metrics to %s", output_dir)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=project_path("configs/evaluation.yaml"))
    parser.add_argument("--data-config", type=Path, default=project_path("configs/data.yaml"))
    args = parser.parse_args()
    configure_logging()
    settings = load_yaml_config(args.config)["evaluation"]
    source = load_yaml_config(args.data_config)
    if settings["protocol"] != "held_out_library":
        parser.error("Snapshot labels support held_out_library only, not deployment ground truth")
    manifest = prepare_evaluation_data(
        project_path(source["dataset"]["raw_dir"]), project_path(settings["dataset_dir"]), settings,
        memory_limit=source["audit"]["memory_limit"],
    )
    if not manifest["counts"]["eligible_users"]:
        parser.error("No users satisfy the configured holdout/training minimums")
    benchmark_split(project_path(settings["dataset_dir"]), project_path(settings["output_dir"]),
                    settings["k_values"])


if __name__ == "__main__":
    main()
