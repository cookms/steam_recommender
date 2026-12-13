"""Numerical cosine, sparse ranking and frozen benchmark contracts."""

import json
import shutil

import numpy as np
import pandas as pd
import pytest

from steam_recommender.data.split import prepare_evaluation_data
from steam_recommender.evaluation.item_similarity_benchmark import benchmark_item_similarity
from steam_recommender.models.item_similarity import (
    SIGNALS,
    ItemSimilarityRecommender,
    top_indices,
)
from steam_recommender.utils.config import load_yaml_config
from steam_recommender.utils.paths import project_path


def training(path):
    frame = pd.DataFrame([
        ["a", 10, 1., 0.], ["a", 20, 3., None],
        ["b", 10, 1., 0.], ["b", 30, 1., 0.],
        ["c", 20, 1., 0.], ["c", 30, 1., 0.], ["c", 40, 0., 0.],
    ], columns=["user_id", "app_id", "playtime_forever", "playtime_recent"])
    frame.to_parquet(path, index=False)
    return frame


@pytest.mark.parametrize("signal", SIGNALS)
def test_hand_cosine_and_roundtrip(tmp_path, signal):
    path = tmp_path / "train.parquet"
    frame = training(path)
    model = ItemSimilarityRecommender.fit(path, {10, 20, 30, 40, 50}, signal, 10, 2)
    graph = model.similarity.toarray()
    expected = .5 if signal != "log_playtime" else 2 / np.sqrt(10)
    assert graph[0, 1] == pytest.approx(expected)
    assert np.diag(graph).tolist() == [0.] * 5
    assert graph[2, 3] == pytest.approx(1 / np.sqrt(2) if signal == "ownership" else 0)
    # Hand-computed aggregation: log weights reorder a's own seed 10 above
    # candidate 30; binary played ranks 30 first. Ownership adds c's weak 40.
    expected_ranking = {"ownership": [30, 40, 10, 20, 50],
                        "played": [30, 10, 20, 40, 50],
                        "log_playtime": [10, 30, 20, 40, 50]}
    assert model.recommend("a", 5, set()) == expected_ranking[signal]
    assert model.recommend("a", 5, set()) != model.recommend("b", 5, set())
    assert model.recommend("a", 1, {10, 20, 40}) == [30]
    assert model.recommend("unknown", 10, {20, 999}) == [10, 30, 40, 50]
    assert model.recommend("a", 10, {10, 20, 30, 40, 50}) == []
    model.save(tmp_path / "model.npz")
    restored = ItemSimilarityRecommender.load(tmp_path / "model.npz")
    np.testing.assert_array_equal(restored.history.toarray(), model.history.toarray())
    np.testing.assert_array_equal(restored.similarity.toarray(), graph)
    for user in ("a", "b", "c", "unknown"):
        assert restored.recommend(user, 5, {10}) == model.recommend(user, 5, {10})
    frame.iloc[::-1].to_parquet(path, index=False)
    repeated = ItemSimilarityRecommender.fit(path, {10, 20, 30, 40, 50}, signal, 10, 1)
    np.testing.assert_array_equal(repeated.similarity.toarray(), graph)


def test_neighbors_ties_and_zero_fallback(tmp_path):
    path = tmp_path / "train.parquet"
    training(path)
    model = ItemSimilarityRecommender.fit(path, {10, 20, 30, 40}, "played", 1, 2)
    assert model.similarity.getrow(0).indices.tolist() == [1]
    assert np.max(np.diff(model.similarity.indptr)) == 1
    assert model.recommend("b", 10, {10, 30}) == [20, 40]
    assert top_indices(np.array([1., 2., 2., 2.]), np.array([4, 3, 2, 1]), 2).tolist() == [3, 2]


def test_invalid_training_settings_and_empty_catalog(tmp_path):
    path = tmp_path / "train.parquet"
    frame = training(path)
    for kwargs in ({"signal": "bad"}, {"neighbors": 0}, {"block_size": True}):
        with pytest.raises(ValueError):
            ItemSimilarityRecommender.fit(path, {10}, **kwargs)
    empty = ItemSimilarityRecommender.fit(path, set())
    assert empty.recommend("a", 2, set()) == []
    with pytest.raises(ValueError):
        empty.recommend("a", 0, set())
    pd.concat([frame, frame.iloc[:1]]).to_parquet(path, index=False)
    with pytest.raises(ValueError, match="unique"):
        ItemSimilarityRecommender.fit(path, {10})
    frame.loc[0, "playtime_forever"] = float("nan")
    frame.to_parquet(path, index=False)
    with pytest.raises(ValueError, match="valid"):
        ItemSimilarityRecommender.fit(path, {10})


def test_frozen_benchmark_selection_provenance_and_tampering(tmp_path):
    raw, dataset, output = tmp_path / "raw", tmp_path / "split", tmp_path / "reports"
    shutil.copytree(project_path("data/sample/evaluation"), raw / "0")
    config = load_yaml_config(project_path("configs/evaluation.yaml"))["evaluation"].copy()
    config["min_item_train_users"] = 2
    prepare_evaluation_data(raw, dataset, config, require_manifest=False)
    settings = load_yaml_config(project_path("configs/item_similarity.yaml"))["item_similarity"]
    settings.update(artifact_path=str(tmp_path / "model.npz"),
                    metrics_path=str(tmp_path / "metrics/item.json"))
    result = benchmark_item_similarity(dataset, output, settings, [5, 10, 20])
    assert result == json.loads((output / "item_similarity.json").read_text())
    selected = max(SIGNALS, key=lambda s: result["results"][s]["validation"]["metrics"][
        "10"]["ndcg"])
    assert result["selection"]["signal"] == selected
    assert result["artifact_validation_roundtrip_exact"]
    assert result["results"][selected]["test"]["targets_outside_training_catalog"] == 2
    repeated = benchmark_item_similarity(dataset, output, settings, [5, 10, 20])
    assert repeated["results"] == result["results"]
    assert repeated["selected_model_sha256"] == result["selected_model_sha256"]
    # Even enormous hidden minutes never enter fitting.
    before = ItemSimilarityRecommender.load(tmp_path / "model.npz")
    hidden = pd.read_parquet(dataset / "test.parquet")
    hidden["playtime_forever"] *= 10000
    hidden.to_parquet(dataset / "test.parquet", index=False)
    after = ItemSimilarityRecommender.fit(dataset / "train.parquet", set(before.items), selected)
    np.testing.assert_array_equal(before.similarity.toarray(), after.similarity.toarray())
    with pytest.raises(ValueError, match="differs from manifest"):
        benchmark_item_similarity(dataset, output, settings, [5, 10, 20])
