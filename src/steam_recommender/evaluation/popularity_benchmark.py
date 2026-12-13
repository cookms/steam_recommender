"""Compare training-only popularity definitions on the frozen Pass 3 protocol."""

from __future__ import annotations

import argparse
import csv
import logging
import tempfile
from pathlib import Path

import duckdb

from steam_recommender.data.download import sha256_file, write_json
from steam_recommender.data.split import SPLIT_KEYS
from steam_recommender.evaluation.benchmark import evaluation_cases, verify_split
from steam_recommender.evaluation.evaluator import CatalogOrderDummy, evaluate
from steam_recommender.models.popularity import POPULARITY_MODES, PopularityRecommender
from steam_recommender.utils.config import load_yaml_config
from steam_recommender.utils.logging import configure_logging
from steam_recommender.utils.paths import project_path

LOGGER = logging.getLogger(__name__)


def benchmark_popularity(
    dataset_dir: Path, output_dir: Path, model_settings: dict, k_values: list[int],
) -> dict:
    dataset_dir, output_dir = Path(dataset_dir).resolve(), Path(output_dir).resolve()
    if dataset_dir == output_dir or dataset_dir in output_dir.parents:
        raise ValueError("Metrics must be separate from user-level split artifacts")
    manifest = verify_split(dataset_dir)
    modes = model_settings["popularity_modes"]
    selection_k = model_settings["selection_k"]
    selection_metric = model_settings["selection_metric"]
    if not modes or len(set(modes)) != len(modes) or set(modes) - set(POPULARITY_MODES):
        raise ValueError("Popularity modes must be nonempty, unique, supported definitions")
    if selection_metric not in {"recall", "ndcg", "hit_rate", "map", "precision"}:
        raise ValueError("Unsupported validation selection metric")
    if type(selection_k) is not int or selection_k not in k_values:
        raise ValueError("Selection K must be one of the evaluated K values")
    spill_parent = project_path("data/interim")
    spill_parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="popularity-", dir=spill_parent) as spill:
        with duckdb.connect(config={"memory_limit": "2GB", "threads": 4,
                                    "temp_directory": spill}) as connection:
            catalog = frozenset(row[0] for row in connection.read_parquet(
                str(dataset_dir / "training_catalog.parquet"),
            ).project("app_id").fetchall())
            LOGGER.info("Fitting popularity statistics from training ownership only")
            stats = PopularityRecommender.fit_statistics(
                connection, dataset_dir / "train.parquet", catalog,
            )
            models = {mode: PopularityRecommender(stats, mode) for mode in modes}
            models["catalog_order_dummy"] = CatalogOrderDummy(catalog)
            results = {name: {} for name in models}
            selected = None
            for stage in ("validation", "test"):
                for name, model in models.items():
                    LOGGER.info("Evaluating %s: %s", stage, name)
                    results[name][stage] = evaluate(
                        model, evaluation_cases(connection, dataset_dir, stage),
                        catalog, k_values, include_coverage=True,
                    )
                if stage == "validation":
                    if not results[modes[0]][stage]["users"]:
                        raise ValueError("Cannot select a popularity mode without validation users")
                    selected = max(modes, key=lambda name: results[name][stage]["metrics"][
                        str(selection_k)
                    ][selection_metric])
                    LOGGER.info("Selected %s on validation %s@%d before test evaluation",
                                selected, selection_metric, selection_k)
    model_path = project_path(model_settings["artifact_path"])
    models[selected].save(model_path)
    result = {
        "schema_version": 1, "protocol": "held_out_library", "training_refit_for_test": False,
        "split_manifest_sha256": sha256_file(dataset_dir / "split_manifest.json"),
        "source_provenance": manifest["provenance"], "split_settings": manifest["split_settings"],
        "split_counts": manifest["counts"], "catalog_items": len(catalog),
        "selection": {"mode": selected, "stage": "validation", "metric": selection_metric,
                      "k": selection_k, "tie_order": modes},
        "selected_model_sha256": sha256_file(model_path),
        "fit_input_sha256": manifest["files"]["train.parquet"]["sha256"],
        "coverage_definition": "distinct recommended items at K / fixed training catalog size",
        "recent_semantics": "sum known training minutes; lower bound; all-unknown sum is zero",
        "unknown_recent_records_in_catalog": sum(row["unknown_recent_records"] for row in stats),
        "results": results,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, stages in results.items():
        for stage, summary in stages.items():
            for k, metrics in summary["metrics"].items():
                rows.append({"model": name, "stage": stage, "k": k,
                             "users": summary["users"], **metrics})
    csv_path = output_dir / "popularity.csv"
    temporary = csv_path.with_suffix(".csv.tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(csv_path)
    write_json(output_dir / "popularity.json", result)
    metrics_path = project_path(model_settings["metrics_path"])
    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    write_json(metrics_path, result)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=project_path("configs/evaluation.yaml"))
    parser.add_argument("--model-config", type=Path, default=project_path("configs/model.yaml"))
    args = parser.parse_args()
    configure_logging()
    evaluation = load_yaml_config(args.config)["evaluation"]
    model = load_yaml_config(args.model_config)["model"]
    if evaluation["protocol"] != "held_out_library" or model["type"] != "popularity":
        parser.error("Expected held_out_library evaluation and a popularity model")
    dataset = project_path(evaluation["dataset_dir"])
    manifest = verify_split(dataset)
    if manifest["split_settings"] != {key: evaluation[key] for key in SPLIT_KEYS}:
        parser.error("Evaluation settings differ from saved split; rebuild with evaluate_dummy.py")
    benchmark_popularity(dataset, project_path(evaluation["output_dir"]), model,
                         evaluation["k_values"])


if __name__ == "__main__":
    main()
