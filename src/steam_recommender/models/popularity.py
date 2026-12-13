"""Global training-only popularity; deterministic descending score/app-ID ties."""

from __future__ import annotations

import json
import math
from collections.abc import Set
from pathlib import Path

import duckdb

from steam_recommender.data.download import write_json

POPULARITY_MODES = ("player_count", "owner_count", "total_playtime", "recent_playtime")


class PopularityRecommender:
    """Rank a fixed eligible catalog, filtering the caller's observed ownership.

    Scores are aggregate training statistics. Recent time sums known values only;
    this is a lower bound, with all-unknown aggregates represented by zero.
    Unknown recent records are counted separately in fitted statistics.
    """

    def __init__(self, statistics: list[dict], mode: str = "player_count"):
        if mode not in POPULARITY_MODES:
            raise ValueError(f"Unknown popularity mode: {mode}")
        ids = [row["app_id"] for row in statistics]
        if len(set(ids)) != len(ids):
            raise ValueError("Popularity statistics must have unique application IDs")
        for row in statistics:
            if type(row["app_id"]) is not int or row["app_id"] <= 0:
                raise ValueError("Application IDs must be positive integers")
            if any(not math.isfinite(row[key]) or row[key] < 0 for key in POPULARITY_MODES):
                raise ValueError("Popularity scores must be finite and nonnegative")
        self.statistics = sorted(statistics, key=lambda row: row["app_id"])
        self.mode = mode
        self.ranking = tuple(row["app_id"] for row in sorted(
            statistics, key=lambda row: (-row[mode], row["app_id"]),
        ))

    @staticmethod
    def fit_statistics(connection, train_path: Path, catalog: Set[int]) -> list[dict]:
        """Aggregate only the supplied training file, never labels or audit totals."""
        connection.read_parquet(str(train_path)).create_view("popularity_train", replace=True)
        bad = connection.execute("""
            SELECT count(*) FROM popularity_train WHERE user_id IS NULL OR trim(user_id)=''
                OR app_id IS NULL OR app_id<=0 OR playtime_forever IS NULL
                OR NOT isfinite(playtime_forever) OR playtime_forever<0
                OR (playtime_recent IS NOT NULL AND
                    (NOT isfinite(playtime_recent) OR playtime_recent<0))
        """).fetchone()[0]
        duplicates = connection.execute("""
            SELECT count(*)-count(DISTINCT (user_id,app_id)) FROM popularity_train
        """).fetchone()[0]
        if bad or duplicates:
            raise ValueError("Training ownership must be valid and unique per user/application")
        cursor = connection.execute("""
            SELECT app_id, count(*) owner_count,
                count(*) FILTER (WHERE playtime_forever>0) player_count,
                sum(playtime_forever)::DOUBLE total_playtime,
                coalesce(sum(playtime_recent),0)::DOUBLE recent_playtime,
                count(*) FILTER (WHERE playtime_recent IS NULL) unknown_recent_records
            FROM popularity_train GROUP BY app_id ORDER BY app_id
        """)
        fields = [column[0] for column in cursor.description]
        rows = {row[0]: dict(zip(fields, row, strict=True)) for row in cursor.fetchall()}
        return [rows.get(app_id, {
            "app_id": app_id, **dict.fromkeys(POPULARITY_MODES, 0), "unknown_recent_records": 0,
        }) for app_id in sorted(catalog)]

    @classmethod
    def fit(cls, train_path: Path, catalog: Set[int], mode: str = "player_count"):
        with duckdb.connect(config={"memory_limit": "2GB", "threads": 4}) as connection:
            return cls(cls.fit_statistics(connection, train_path, catalog), mode)

    def recommend(self, user_id: str, k: int, excluded: Set[int]) -> list[int]:
        """Use train-owned exclusions for the benchmark; full ownership for deployment."""
        if type(k) is not int or k <= 0:
            raise ValueError("K must be a positive integer")
        result = []
        for app_id in self.ranking:
            if app_id not in excluded:
                result.append(app_id)
                if len(result) == k:
                    break
        return result

    def save(self, path: Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        write_json(path, {"schema_version": 1, "mode": self.mode, "statistics": self.statistics})

    @classmethod
    def load(cls, path: Path):
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        if payload["schema_version"] != 1:
            raise ValueError("Unsupported popularity model version")
        return cls(payload["statistics"], payload["mode"])
