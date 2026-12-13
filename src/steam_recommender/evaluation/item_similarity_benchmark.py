"""Validation-selected item cosine versus player count, without test refitting."""

from __future__ import annotations

import argparse
import csv
import logging
from pathlib import Path
from time import perf_counter

import duckdb

from steam_recommender.data.download import sha256_file, write_json
from steam_recommender.data.split import SPLIT_KEYS
from steam_recommender.evaluation.benchmark import evaluation_cases, verify_split
from steam_recommender.evaluation.evaluator import evaluate
from steam_recommender.models.item_similarity import SIGNALS, ItemSimilarityRecommender
from steam_recommender.models.popularity import PopularityRecommender
from steam_recommender.utils.config import load_yaml_config
from steam_recommender.utils.logging import configure_logging
from steam_recommender.utils.paths import project_path

LOGGER = logging.getLogger(__name__)


def benchmark_item_similarity(dataset_dir: Path, output_dir: Path, settings: dict,
                              k_values: list[int]) -> dict:
    dataset_dir, output_dir = Path(dataset_dir).resolve(), Path(output_dir).resolve()
    if dataset_dir == output_dir or dataset_dir in output_dir.parents:
        raise ValueError("Metrics must be separate from user-level split artifacts")
    signals = settings["signals"]
    metric, selection_k = settings["selection_metric"], settings["selection_k"]
    if not signals or len(set(signals)) != len(signals) or set(signals) - set(SIGNALS):
        raise ValueError("Signals must be nonempty, unique supported definitions")
    if metric not in {"ndcg", "recall", "hit_rate", "map", "precision"}:
        raise ValueError("Unsupported validation selection metric")
    if type(selection_k) is not int or selection_k not in k_values:
        raise ValueError("Selection K must be one of the evaluated K values")
    manifest = verify_split(dataset_dir)
    model_path = project_path(settings["artifact_path"])
    results, resources = {}, {}
    selected, best_score = None, float("-inf")
    with duckdb.connect(config={"memory_limit": "2GB", "threads": 4}) as con:
        catalog = frozenset(r[0] for r in con.read_parquet(
            str(dataset_dir / "training_catalog.parquet")
        ).project("app_id").fetchall())
        baseline = PopularityRecommender.fit(dataset_dir / "train.parquet", catalog)
        for signal in signals:
            LOGGER.info("Fitting cosine: %s", signal)
            start = perf_counter()
            model = ItemSimilarityRecommender.fit(
                dataset_dir / "train.parquet", catalog, signal,
                settings["neighbors"], settings["block_size"],
            )
            resources[signal] = {
                "fit_seconds": perf_counter() - start,
                "history_nnz": model.history.nnz, "similarity_nnz": model.similarity.nnz,
                "sparse_array_bytes": sum(
                    a.nbytes for m in (model.history, model.similarity)
                    for a in (m.data, m.indices, m.indptr)
                ),
                "dense_similarity_bytes_avoided": len(catalog) ** 2 * 8,
                "dense_block_bytes": min(settings["block_size"], len(catalog)) * len(catalog) * 8,
            }
            start = perf_counter()
            results[signal] = {"validation": evaluate(
                model, evaluation_cases(con, dataset_dir, "validation"), catalog, k_values,
                include_coverage=True,
            )}
            resources[signal]["validation_seconds"] = perf_counter() - start
            score = results[signal]["validation"]["metrics"][str(selection_k)][metric]
            if score is None:
                raise ValueError("Cannot select a model without validation users")
            if score > best_score:
                selected, best_score = signal, score
                model.save(model_path)
            del model
        LOGGER.info("Selected %s on validation %s@%d; now evaluating test",
                    selected, metric, selection_k)
        restored = ItemSimilarityRecommender.load(model_path)
        # Evaluate the persisted artifact itself, and verify exact validation reproduction.
        reproduced = evaluate(restored, evaluation_cases(con, dataset_dir, "validation"),
                              catalog, k_values, include_coverage=True)
        if reproduced != results[selected]["validation"]:
            raise ValueError("Persisted model failed validation reproduction")
        results[selected]["test"] = evaluate(
            restored, evaluation_cases(con, dataset_dir, "test"), catalog, k_values,
            include_coverage=True,
        )
        results["player_count"] = {
            stage: evaluate(baseline, evaluation_cases(con, dataset_dir, stage), catalog,
                            k_values, include_coverage=True)
            for stage in ("validation", "test")
        }
    result = {
        "schema_version": 1, "protocol": "held_out_library", "training_refit_for_test": False,
        "split_manifest_sha256": sha256_file(dataset_dir / "split_manifest.json"),
        "fit_input_sha256": manifest["files"]["train.parquet"]["sha256"],
        "source_provenance": manifest["provenance"], "split_settings": manifest["split_settings"],
        "split_counts": manifest["counts"], "catalog_items": len(catalog),
        "selection": {"signal": selected, "stage": "validation", "metric": metric,
                      "k": selection_k, "tie_order": signals},
        "settings": settings, "selected_model_sha256": sha256_file(model_path),
        "artifact_validation_roundtrip_exact": True,
        "history_scope": "training catalog only; same signal as cosine input",
        "zero_score_fallback": "ascending eligible app ID",
        "coverage_definition": "distinct recommended items at K / fixed training catalog size",
        "resources": resources, "results": results,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "item_similarity.json"
    json_path.unlink(missing_ok=True)
    rows = [{"model": name, "stage": stage, "k": k, "users": summary["users"], **values}
            for name, stages in results.items() for stage, summary in stages.items()
            for k, values in summary["metrics"].items()]
    csv_path = output_dir / "item_similarity.csv"
    temporary = csv_path.with_suffix(".csv.tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(csv_path)
    metrics_path = project_path(settings["metrics_path"])
    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    write_json(metrics_path, result)
    write_json(json_path, result)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=project_path("configs/evaluation.yaml"))
    parser.add_argument("--model-config", type=Path, default=project_path(
        "configs/item_similarity.yaml"))
    args = parser.parse_args()
    configure_logging()
    evaluation = load_yaml_config(args.config)["evaluation"]
    settings = load_yaml_config(args.model_config)["item_similarity"]
    dataset = project_path(evaluation["dataset_dir"])
    manifest = verify_split(dataset)
    if evaluation["protocol"] != "held_out_library":
        parser.error("Expected held_out_library evaluation")
    if manifest["split_settings"] != {key: evaluation[key] for key in SPLIT_KEYS}:
        parser.error("Evaluation settings differ from the saved split")
    benchmark_item_similarity(dataset, project_path(evaluation["output_dir"]), settings,
                              evaluation["k_values"])
