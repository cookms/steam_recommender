"""Hand-counted population, duplicate, boundary, and filter expectations."""

import csv
import json
import math

import numpy as np
import pytest

from steam_recommender.data.audit import HEADERS, audit_dataset, distribution
from steam_recommender.utils.config import load_yaml_config
from steam_recommender.utils.paths import project_path


def settings():
    config = load_yaml_config(project_path("configs/data.yaml"))["audit"].copy()
    config.update(user_minimums=[1, 2], item_minimums=[1, 2], memory_limit="128MB")
    return config


def source_fixture(root):
    sources = {
        "users.csv": [[name] for name in ["u0", "u1", "u2", "u3", "u4", "idle"]],
        "games.csv": [[i, "Game", 1, 1, 0, "[]", "[]", "description", 1] for i in range(1, 6)],
        "friends.csv": [["u1", "u2"]],
        "users_games.csv": [
            ["u1", 1, 0, 0], ["u1", 2, 10, 60], ["u1", 3, 0, 600],
            ["u2", 1, 40, 30], ["u2", 2, 0, 1], ["u2", 4, 0, 10],
            ["u3", 3, "", 5], ["u3", 5, 0, "bad"], ["u4", 5, 0, -1],
        ],
    }
    for partition in ["0", "20000"]:
        folder = root / partition
        folder.mkdir(parents=True)
        for name, header in HEADERS.items():
            if partition == "0":
                rows = sources[name]
            else:
                rows = [["u1", 1, 0, 0], ["u2", 4, 0, 20]] if name == "users_games.csv" else []
            with (folder / name).open("w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(header)
                writer.writerows(rows)


def test_full_population_audit_handles_duplicates_and_missing_signals(tmp_path):
    raw = tmp_path / "raw"
    source_fixture(raw)
    original = {path: path.read_bytes() for path in raw.rglob("*.csv")}
    report = audit_dataset(raw, tmp_path / "output", settings(), require_manifest=False)
    assert all(path.read_bytes() == content for path, content in original.items())
    assert report == json.loads((tmp_path / "output/audit_summary.json").read_text())
    quality = report["quality"]
    assert quality["source_ownership_rows"] == 11
    assert quality["invalid_rows_excluded"] == 2
    assert quality["distinct_valid_pairs"] == 7
    assert quality["exact_duplicate_rows_removed"] == 1
    assert quality["conflicting_pairs_excluded"] == 1
    assert quality["conflicting_rows"] == 2
    assert quality["recent_only_signals_quarantined"] == 1
    assert quality["audited_ownership_pairs"] == 6
    assert report["engagement"] == {
        "total_owned": 6, "never_played": 1, "low_playtime": 3,
        "moderate_playtime": 1, "high_playtime": 1,
        "recently_played": 1, "unknown_recent": 2,
    }
    activity = report["activity"]
    assert activity["user_activity.owned_games"]["count"] == 6
    assert activity["user_activity.owned_games"]["zero_count"] == 3
    assert activity["item_activity.owners"]["count"] == 5
    assert activity["item_activity.owners"]["zero_count"] == 2
    strengths = {row["candidate"]: row for row in report["strength_candidates"]}
    assert strengths["A_ownership"]["mean"] == 1
    assert strengths["B_played"]["mean"] == pytest.approx(5/6)
    assert strengths["C_log_minutes"]["mean"] == pytest.approx(
        sum(math.log1p(x) for x in [0, 60, 600, 30, 1, 5])/6,
    )
    assert strengths["D_a1.0_b1.0_g0.0"]["zero_strength_pairs"] == 0
    assert strengths["E_a1.0_b1.0_g1.0"]["unknown_pairs"] == 2
    joint = next(row for row in report["retention"]["joint_thresholds"]
                 if row["minimum_played_games"] == row["minimum_players"] == 2)
    assert joint["retained_ownerships"] == joint["retained_engaged"] == 3
    assert joint["users_below_min_after"] == joint["items_below_min_after"] == 1
    assert joint["ownership_fraction"] == .5


def test_distribution_keeps_zeros_and_counts_all_bins():
    summary = distribution(np.array([0, 0, 1, 3]))
    assert summary["zero_count"] == 2
    assert summary["quantiles"]["p50"] == .5
    assert sum(summary["histogram"]["counts"]) == 4
    assert distribution(np.array([]))["count"] == 0


def test_requires_manifest_and_complete_partitions(tmp_path):
    raw = tmp_path / "raw"
    source_fixture(raw)
    with pytest.raises(ValueError, match="manifest required"):
        audit_dataset(raw, tmp_path / "out", settings())
    (raw / "20000/games.csv").unlink()
    with pytest.raises(ValueError, match="all four"):
        audit_dataset(raw, tmp_path / "out", settings(), require_manifest=False)


def test_rejects_output_inside_raw_and_invalid_bins(tmp_path):
    with pytest.raises(ValueError, match="separate"):
        audit_dataset(tmp_path, tmp_path / "output", settings())
    config = settings()
    config["high_playtime_minutes"] = config["low_playtime_minutes"]
    with pytest.raises(ValueError, match="0 < low < high"):
        audit_dataset(tmp_path / "raw", tmp_path / "out", config)
