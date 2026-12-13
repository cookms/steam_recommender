"""End-to-end source -> holdout -> dummy metrics, with synthetic relational data."""

import json
import shutil

import pandas as pd
import pytest

from steam_recommender.data.split import prepare_evaluation_data, validate_settings
from steam_recommender.evaluation.benchmark import benchmark_split
from steam_recommender.utils.config import load_yaml_config
from steam_recommender.utils.paths import project_path


def settings():
    config = load_yaml_config(project_path("configs/evaluation.yaml"))["evaluation"].copy()
    config["min_item_train_users"] = 2
    return config


def copy_source(tmp_path):
    raw = tmp_path / "raw"
    shutil.copytree(project_path("data/sample/evaluation"), raw / "0")
    return raw


def read_stages(folder):
    return {name: pd.read_parquet(folder / f"{name}.parquet")
            for name in ["train", "validation", "test"]}


def pairs(frame):
    return set(zip(frame.user_id, frame.app_id, strict=True))


def test_split_disjoint_conserves_ownership_and_uses_only_training_support(tmp_path):
    raw = copy_source(tmp_path)
    output = tmp_path / "split"
    manifest = prepare_evaluation_data(raw, output, settings(), require_manifest=False)
    stages = read_stages(output)
    train, validation, test = [stages[name] for name in ["train", "validation", "test"]]
    assert manifest["counts"]["observed_owned"] == 21
    assert manifest["counts"]["observed_engaged"] == 18
    assert manifest["counts"]["eligible_users"] == 3
    assert len(train) == 15 and len(validation) == len(test) == 3
    assert not (pairs(train) & pairs(validation) or pairs(train) & pairs(test)
                or pairs(validation) & pairs(test))
    assert len(pairs(train) | pairs(validation) | pairs(test)) == 21
    assert validation.playtime_forever.gt(0).all() and test.playtime_forever.gt(0).all()
    assert train.playtime_forever.eq(0).sum() == 3
    assert train[train.user_id == "synthetic-u3"].shape[0] == 3
    positive_train = train[train.playtime_forever > 0].groupby("user_id").size()
    assert positive_train.reindex(validation.user_id).ge(3).all()
    catalog = pd.read_parquet(output / "training_catalog.parquet")
    expected = train[train.playtime_forever > 0].groupby("app_id").size()
    assert dict(zip(catalog.app_id, catalog.support, strict=True)) == (
        expected[expected >= 2].to_dict()
    )


def test_seeded_split_is_order_partition_and_user_subset_independent(tmp_path):
    raw = copy_source(tmp_path)
    first = tmp_path / "first"
    prepare_evaluation_data(raw, first, settings(), require_manifest=False)
    expected = read_stages(first)
    path = raw / "0/users_games.csv"
    original = pd.read_csv(path)
    original.sample(frac=1, random_state=9).to_csv(path, index=False)
    (raw / "0").rename(raw / "different-partition")
    second = tmp_path / "second"
    prepare_evaluation_data(raw, second, settings(), require_manifest=False)
    for stage, frame in read_stages(second).items():
        pd.testing.assert_frame_equal(frame, expected[stage])
    path = raw / "different-partition/users_games.csv"
    original[original.user_id != "synthetic-u2"].to_csv(path, index=False)
    third = tmp_path / "third"
    prepare_evaluation_data(raw, third, settings(), require_manifest=False)
    for stage, frame in read_stages(third).items():
        pd.testing.assert_frame_equal(
            frame,
            expected[stage][expected[stage].user_id != "synthetic-u2"].reset_index(drop=True),
        )
    changed_settings = settings()
    changed_settings["random_state"] = 1337
    changed = tmp_path / "changed"
    prepare_evaluation_data(raw, changed, changed_settings, require_manifest=False)
    assert pairs(pd.read_parquet(changed / "test.parquet")) != pairs(
        pd.read_parquet(third / "test.parquet"),
    )


def test_dummy_benchmark_repeatability_artifacts_and_integrity(tmp_path):
    raw = copy_source(tmp_path)
    dataset, metrics = tmp_path / "split", tmp_path / "metrics"
    prepare_evaluation_data(raw, dataset, settings(), require_manifest=False)
    report = benchmark_split(dataset, metrics, [1, 5])
    assert report == benchmark_split(dataset, metrics, [1, 5])
    assert report == json.loads((metrics / "catalog_order_dummy.json").read_text())
    table = pd.read_csv(metrics / "catalog_order_dummy.csv")
    assert len(table) == 4
    assert set(table.stage) == {"validation", "test"}
    assert report["stages"]["validation"]["users"] == 3
    assert report["stages"]["test"]["users"] == 3
    assert report["stages"]["validation"]["metrics"]["1"]["recall"] == pytest.approx(2/3)
    assert report["stages"]["validation"]["targets_outside_training_catalog"] == 1
    test = report["stages"]["test"]
    assert test["targets_outside_training_catalog"] == 2
    assert test["metrics"]["1"]["recall"] == 0
    assert test["metrics"]["5"]["recall"] == pytest.approx(1/3)
    assert test["metrics"]["5"]["ndcg"] == pytest.approx(1/6)
    assert test["metrics"]["5"]["map"] == pytest.approx(1/9)
    assert report["training_refit_for_test"] is False
    for stage in report["stages"].values():
        assert stage["held_out_positives"] == 3
    with (dataset / "train.parquet").open("ab") as handle:
        handle.write(b"changed")
    with pytest.raises(ValueError, match="differs from manifest"):
        benchmark_split(dataset, metrics, [1])


def test_catalog_cutoff_never_resamples_or_drops_hidden_targets(tmp_path):
    raw = copy_source(tmp_path)
    config = settings()
    config["min_item_train_users"] = 100
    dataset = tmp_path / "split"
    prepare_evaluation_data(raw, dataset, config, require_manifest=False)
    report = benchmark_split(dataset, tmp_path / "metrics", [5])
    assert report["catalog_items"] == 0
    for stage in report["stages"].values():
        assert stage["users"] == stage["targets_outside_training_catalog"] == 3
        assert all(value == 0 for value in stage["metrics"]["5"].values())


def test_configurable_multiple_holdouts_leave_training_minimum(tmp_path):
    raw = copy_source(tmp_path)
    config = settings()
    config.update(min_user_engaged=6, validation_items=2)
    dataset = tmp_path / "split"
    manifest = prepare_evaluation_data(raw, dataset, config, require_manifest=False)
    assert manifest["counts"]["eligible_users"] == 1
    assert len(pd.read_parquet(dataset / "validation.parquet")) == 2
    assert len(pd.read_parquet(dataset / "test.parquet")) == 1


@pytest.mark.parametrize("key,value", [
    ("random_state", True), ("validation_items", 0), ("test_items", -1),
    ("min_train_engaged", 0), ("min_item_train_users", 1.5), ("min_user_engaged", 4),
])
def test_invalid_split_settings_rejected(key, value):
    config = settings()
    config[key] = value
    with pytest.raises(ValueError):
        validate_settings(config)
