"""Exercise CSV-to-parquet ingestion and source audit reproducibility."""

import json

import pandas as pd
import pytest
import yaml

from steam_recommender.data.ingest_ownership import ingest, read_source
from steam_recommender.data.schemas import SCHEMAS, SchemaError, validate_dataset
from steam_recommender.utils.paths import project_path


def test_sample_roundtrip_and_reproducible_statistics(tmp_path):
    config = project_path("configs/ingestion.sample.yaml")
    report = ingest(config, tmp_path)
    assert report == ingest(config, tmp_path)
    assert report == json.loads((tmp_path / "ingestion_report.json").read_text())
    tables = {name: pd.read_parquet(tmp_path / f"{name}.parquet") for name in SCHEMAS}
    validate_dataset(tables)
    assert set(tables["users"].user_id) == {"0001", "9007199254740993", "NA", "idle"}
    assert report["sources"]["ownerships"]["exact_duplicates_removed"] == 1
    assert report["sources"]["friendships"]["exact_duplicates_removed"] == 1
    assert report["sources"]["ownerships"]["null_counts"]["last_two_weeks"] == 2
    assert report["statistics"] == {
        "rows": {"users": 4, "games_source": 10, "ownerships": 17, "friendships": 2},
        "users_with_at_least_2_owned_games": 3,
        "users_with_at_least_5_played_games": 2,
        "users_with_at_least_10_played_games": 1,
        "zero_playtime_ownerships": 2, "zero_playtime_fraction": 2 / 17,
        "missing_recent_playtime": 2,
    }


def write_manifest(tmp_path, csv_text, **extra):
    (tmp_path / "raw.csv").write_text(csv_text, encoding="utf-8")
    manifest = {
        "playtime_unit": "hours", "user_id_kind": "unknown", "output_dir": "out",
        "sources": {"ownerships": {"path": "raw.csv", "columns": {
            "USER ID": "user_id", "APP ID": "app_id", "TIME": "playtime_forever",
        }}}, **extra,
    }
    path = tmp_path / "manifest.yaml"
    path.write_text(yaml.safe_dump(manifest), encoding="utf-8")
    return path


def test_ownership_only_derives_dimensions_and_typed_empty_edges(tmp_path):
    path = write_manifest(tmp_path, "USER ID,APP ID,TIME\nu,10,0.5\n")
    report = ingest(path)
    assert report["derived_tables"] == ["friendships", "games_source", "users"]
    assert pd.read_parquet(tmp_path / "out/ownerships.parquet").playtime_forever[0] == 30
    assert pd.read_parquet(tmp_path / "out/ownerships.parquet").playtime_recent.isna().all()
    assert pd.read_parquet(tmp_path / "out/games_source.parquet").name.isna().all()
    validate_dataset({name: pd.read_parquet(tmp_path / f"out/{name}.parquet") for name in SCHEMAS})


@pytest.mark.parametrize("text", [
    "USER ID,APP ID,TIME\nu,10,-1\n",
    "USER ID,APP ID,TIME\nu,10,1,extra\n",
    "USER ID,APP ID,TIME\nu,10\n",
    "USER ID,APP ID,TIME\nu,10,1\nu,10,2\n",
    "USER ID,APP ID,TIME\n,10,1\n",
])
def test_bad_input_does_not_write_outputs(tmp_path, text):
    path = write_manifest(tmp_path, text)
    with pytest.raises(SchemaError):
        ingest(path)
    assert not (tmp_path / "out").exists()


def test_requires_explicit_units(tmp_path):
    path = write_manifest(tmp_path, "USER ID,APP ID,TIME\nu,10,1\n", playtime_unit="unknown")
    with pytest.raises(SchemaError, match="playtime_unit"):
        ingest(path)


def test_invalid_rerun_preserves_existing_outputs(tmp_path):
    path = write_manifest(tmp_path, "USER ID,APP ID,TIME\nu,10,1\n")
    ingest(path)
    previous = {file.name: file.read_bytes() for file in (tmp_path / "out").iterdir()}
    (tmp_path / "raw.csv").write_text("USER ID,APP ID,TIME\nu,10,-1\n")
    with pytest.raises(SchemaError):
        ingest(path)
    assert previous == {file.name: file.read_bytes() for file in (tmp_path / "out").iterdir()}


def test_rejects_missing_mapped_columns(tmp_path):
    path = tmp_path / "raw.csv"
    path.write_text("User ID\nu\n")
    with pytest.raises(SchemaError, match="missing mapped source columns"):
        read_source(path, {"User ID": "user_id", "App ID": "app_id"})


def test_rejects_output_overlapping_source(tmp_path):
    path = write_manifest(tmp_path, "USER ID,APP ID,TIME\nu,10,1\n")
    manifest = yaml.safe_load(path.read_text())
    (tmp_path / "ownerships.parquet").write_bytes((tmp_path / "raw.csv").read_bytes())
    manifest["sources"]["ownerships"]["path"] = "ownerships.parquet"
    path.write_text(yaml.safe_dump(manifest))
    with pytest.raises(SchemaError, match="overlap"):
        ingest(path, tmp_path)


@pytest.mark.parametrize("header", ["User ID,user-id", ",app_id"])
def test_rejects_ambiguous_or_empty_headers(tmp_path, header):
    path = tmp_path / "bad.csv"
    path.write_text(header + "\n", encoding="utf-8")
    with pytest.raises(SchemaError):
        read_source(path, {})


def test_empty_dataset_has_defined_statistics(tmp_path):
    path = write_manifest(tmp_path, "USER ID,APP ID,TIME\n")
    report = ingest(path)
    assert report["statistics"]["zero_playtime_fraction"] is None
    assert report["statistics"]["rows"]["ownerships"] == 0


@pytest.mark.parametrize("kind", ["orphan_user", "orphan_game", "orphan_friend", "self_edge"])
def test_foreign_keys_and_self_edges(kind, tmp_path):
    destination = tmp_path / "valid"
    ingest(project_path("configs/ingestion.sample.yaml"), destination)
    tables = {name: pd.read_parquet(destination / f"{name}.parquet") for name in SCHEMAS}
    if kind == "orphan_user":
        tables["users"] = tables["users"].iloc[0:0]
    elif kind == "orphan_game":
        tables["games_source"] = tables["games_source"].iloc[0:0]
    else:
        edges = tables["friendships"].copy()
        edges.loc[0, "friend_user_id"] = "missing" if kind == "orphan_friend" else edges.user_id[0]
        tables["friendships"] = edges
    with pytest.raises(SchemaError):
        validate_dataset(tables)
