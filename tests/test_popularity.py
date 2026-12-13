"""Hand-counted popularity statistics and frozen-protocol integration."""

import json
import shutil

import duckdb
import pandas as pd
import pytest

from steam_recommender.data.split import prepare_evaluation_data
from steam_recommender.evaluation.evaluator import CatalogOrderDummy, EvaluationCase, evaluate
from steam_recommender.evaluation.popularity_benchmark import benchmark_popularity
from steam_recommender.models.popularity import POPULARITY_MODES, PopularityRecommender
from steam_recommender.utils.config import load_yaml_config
from steam_recommender.utils.paths import project_path


def training(path):
    frame = pd.DataFrame([
        ["a", 10, 0., 0.], ["a", 20, 10., 3.], ["a", 30, 100., None],
        ["b", 10, 20., 2.], ["b", 20, 0., 0.], ["c", 30, 1., None],
    ], columns=["user_id", "app_id", "playtime_forever", "playtime_recent"])
    frame.to_parquet(path, index=False)
    return frame


def test_hand_counted_scores_ties_missing_recent_and_serialization(tmp_path):
    path = tmp_path / "train.parquet"
    frame = training(path)
    expected = {
        "player_count": [30, 10, 20, 40], "owner_count": [10, 20, 30, 40],
        "total_playtime": [30, 10, 20, 40], "recent_playtime": [20, 10, 30, 40],
    }
    for mode in POPULARITY_MODES:
        model = PopularityRecommender.fit(path, {10, 20, 30, 40}, mode)
        assert model.recommend("unknown-user", 10, set()) == expected[mode]
        assert model.recommend("a", 10, {10, 30}) == (
            [i for i in expected[mode] if i not in {10, 30}]
        )
        model.save(tmp_path / "model.json")
        restored = PopularityRecommender.load(tmp_path / "model.json")
        assert restored.recommend("a", 10, set()) == expected[mode]
        assert restored.statistics == model.statistics
    stats = {r["app_id"]: r for r in model.statistics}
    assert stats[10]["owner_count"] == 2 and stats[10]["player_count"] == 1
    assert stats[30]["total_playtime"] == 101
    assert stats[30]["recent_playtime"] == 0 and stats[30]["unknown_recent_records"] == 2
    frame.iloc[::-1].to_parquet(path, index=False)
    assert PopularityRecommender.fit(path, {10, 20, 30, 40}, "recent_playtime").statistics == (
        model.statistics
    )


def test_training_duplicates_and_invalid_playtime_rejected(tmp_path):
    path = tmp_path / "train.parquet"
    frame = training(path)
    pd.concat([frame, frame.iloc[:1]]).to_parquet(path, index=False)
    with pytest.raises(ValueError, match="unique"):
        PopularityRecommender.fit(path, {10})
    frame.loc[0, "playtime_forever"] = -1
    frame.to_parquet(path, index=False)
    with pytest.raises(ValueError, match="valid"):
        PopularityRecommender.fit(path, {10})
    with pytest.raises(ValueError):
        PopularityRecommender([], "unsupported")
    assert PopularityRecommender([]).recommend("u", 2, set()) == []


def test_catalog_coverage_is_union_at_each_k_over_fixed_inventory():
    catalog = frozenset({1, 2, 3, 4})
    cases = [EvaluationCase("a", frozenset({2}), frozenset({1})),
             EvaluationCase("b", frozenset({1}), frozenset({2}))]
    result = evaluate(CatalogOrderDummy(catalog), cases, catalog, [1, 2], include_coverage=True)
    assert result["metrics"]["1"]["coverage"] == .5
    assert result["metrics"]["2"]["coverage"] == .75
    assert evaluate(CatalogOrderDummy([]), [], set(), [1], include_coverage=True)[
        "metrics"
    ]["1"]["coverage"] is None


def test_frozen_popularity_benchmark_selection_and_repeatability(tmp_path):
    raw, dataset, output = tmp_path / "raw", tmp_path / "split", tmp_path / "results"
    shutil.copytree(project_path("data/sample/evaluation"), raw / "0")
    config = load_yaml_config(project_path("configs/evaluation.yaml"))["evaluation"].copy()
    config["min_item_train_users"] = 2
    prepare_evaluation_data(raw, dataset, config, require_manifest=False)
    model = load_yaml_config(project_path("configs/model.yaml"))["model"].copy()
    model.update(artifact_path=str(tmp_path / "model.json"),
                 metrics_path=str(tmp_path / "metrics.json"))
    result = benchmark_popularity(dataset, output, model, [5, 10, 20])
    assert result == benchmark_popularity(dataset, output, model, [5, 10, 20])
    assert result == json.loads((output / "popularity.json").read_text())
    assert result == json.loads((tmp_path / "metrics.json").read_text())
    expected = max(model["popularity_modes"], key=lambda name: result["results"][name][
        "validation"
    ]["metrics"]["10"]["ndcg"])
    assert result["selection"]["mode"] == expected
    assert len(pd.read_csv(output / "popularity.csv")) == 30
    for stages in result["results"].values():
        assert stages["validation"]["users"] == stages["test"]["users"] == 3
        assert stages["test"]["targets_outside_training_catalog"] == 2
    # Training-only scores stay unchanged when hidden playtime changes.
    with duckdb.connect() as connection:
        before = PopularityRecommender.fit_statistics(
            connection, dataset / "train.parquet", {1, 2, 3},
        )
        hidden = pd.read_parquet(dataset / "test.parquet")
        hidden["playtime_forever"] *= 1000
        hidden.to_parquet(dataset / "test.parquet", index=False)
        after = PopularityRecommender.fit_statistics(
            connection, dataset / "train.parquet", {1, 2, 3},
        )
    assert before == after
    with pytest.raises(ValueError, match="differs from manifest"):
        benchmark_popularity(dataset, output, model, [5, 10, 20])
