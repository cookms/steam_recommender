"""Training-only sparse item cosine with bounded blocks and deterministic ranking."""

from __future__ import annotations

import json
from collections.abc import Sequence, Set
from pathlib import Path

import duckdb
import numpy as np
from scipy import sparse

from steam_recommender.models.popularity import PopularityRecommender

SIGNALS = ("ownership", "played", "log_playtime")


def top_indices(scores: np.ndarray, ids: np.ndarray, k: int) -> np.ndarray:
    """Select positive scores, descending score then ascending opaque item ID."""
    candidates = np.flatnonzero(scores > 0)
    if len(candidates) > k:
        cutoff = np.partition(scores[candidates], -k)[-k]
        above = candidates[scores[candidates] > cutoff]
        tied = candidates[scores[candidates] == cutoff]
        tied = tied[np.argsort(ids[tied])[:k - len(above)]]
        candidates = np.concatenate((above, tied))
    return candidates[np.lexsort((ids[candidates], -scores[candidates]))]


class ItemSimilarityRecommender:
    """Sum directed top-neighbor cosine scores weighted by training history.

    Catalog-supported history only; ownership includes weak unplayed evidence,
    played uses minutes >0, log_playtime uses log1p(lifetime minutes). The same
    signal weights both cosine fitting and history aggregation. Zero-score slots
    use ascending catalog IDs. Callers supply train-owned benchmark exclusions
    or the full known deployment library. Histories are private model artifacts.
    """

    def __init__(self, items: Sequence[int] | np.ndarray, users: Sequence[str],
                 history: sparse.csr_matrix, similarity: sparse.csr_matrix,
                 signal: str, neighbors: int):
        self.items = np.asarray(items, dtype=np.int64)
        self.users = list(users)
        self.user_index = {user: i for i, user in enumerate(self.users)}
        self.history = history.tocsr()
        self.similarity = similarity.tocsr()
        self.signal, self.neighbors = signal, neighbors

    @classmethod
    def fit(cls, train_path: Path, catalog: Set[int], signal: str = "played",
            neighbors: int = 100, block_size: int = 128) -> ItemSimilarityRecommender:
        if signal not in SIGNALS:
            raise ValueError("Unsupported interaction signal")
        if any(type(v) is not int or v < 1 for v in (neighbors, block_size)):
            raise ValueError("Neighbors and block size must be positive integers")
        items = np.array(sorted(catalog), dtype=np.int64)
        with duckdb.connect(config={"memory_limit": "2GB", "threads": 4}) as con:
            # Reuse existing validity/duplicate checks and training contract.
            PopularityRecommender.fit_statistics(con, train_path, catalog)
            users = [r[0] for r in con.execute(
                "SELECT DISTINCT user_id FROM popularity_train ORDER BY user_id"
            ).fetchall()]
            con.execute("CREATE TEMP TABLE item_index(app_id BIGINT, col BIGINT)")
            if len(items):
                con.executemany("INSERT INTO item_index VALUES (?,?)",
                                [(int(item), i) for i, item in enumerate(items)])
            expression = {"ownership": "1.0", "played": "(playtime_forever>0)::DOUBLE",
                          "log_playtime": "ln(1+playtime_forever)"}[signal]
            arrays = con.execute(f"""
                WITH users AS (
                    SELECT user_id, row_number() OVER (ORDER BY user_id)-1 AS row
                    FROM (SELECT DISTINCT user_id FROM popularity_train)
                )
                SELECT row, col, {expression} AS weight FROM popularity_train
                JOIN users USING(user_id) JOIN item_index USING(app_id)
                ORDER BY row, col
            """).fetchnumpy()
        history = sparse.csr_matrix((arrays["weight"], (arrays["row"], arrays["col"])),
                                    shape=(len(users), len(items)))
        history.eliminate_zeros()
        del arrays
        norms = np.sqrt(np.asarray(history.power(2).sum(axis=0)).ravel())
        inverse = np.divide(1., norms, out=np.zeros_like(norms), where=norms > 0)
        normalized = (history @ sparse.diags(inverse)).tocsc()
        row_parts, col_parts, data_parts = [], [], []
        for start in range(0, len(items), block_size):
            stop = min(start + block_size, len(items))
            scores = (normalized[:, start:stop].T @ normalized).toarray()
            for offset, row in enumerate(scores):
                index = start + offset
                row[index] = 0
                chosen = top_indices(row, items, neighbors)
                row_parts.extend([index] * len(chosen))
                col_parts.extend(chosen)
                data_parts.extend(row[chosen])
        graph = sparse.csr_matrix((data_parts, (row_parts, col_parts)),
                                  shape=(len(items), len(items)))
        return cls(items, users, history, graph, signal, neighbors)

    def recommend(self, user_id: str, k: int, excluded: Set[int]) -> list[int]:
        if type(k) is not int or k <= 0:
            raise ValueError("K must be a positive integer")
        scores = np.zeros(len(self.items))
        if user_id in self.user_index:
            row = self.history[self.user_index[user_id]] @ self.similarity
            scores[row.indices] = row.data
        # Searchsorted avoids scanning the entire catalog for typical histories.
        owned = np.array(list(excluded), dtype=np.int64)
        positions = np.searchsorted(self.items, owned)
        valid = positions < len(self.items)
        positions, owned = positions[valid], owned[valid]
        positions = positions[self.items[positions] == owned]
        scores[positions] = -1
        selected = top_indices(scores, self.items, k).tolist()
        if len(selected) < k:
            selected.extend(np.flatnonzero(scores == 0)[:k - len(selected)].tolist())
        return self.items[selected].tolist()

    def save(self, path: Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"schema_version": 1, "signal": self.signal, "neighbors": self.neighbors,
                   "users": self.users}
        arrays = {"items": self.items, "metadata": np.array(json.dumps(payload))}
        for name, matrix in (("history", self.history), ("similarity", self.similarity)):
            for field in ("data", "indices", "indptr", "shape"):
                arrays[f"{name}_{field}"] = np.asarray(getattr(matrix, field))
        with path.open("wb") as handle:
            np.savez_compressed(handle, **arrays)

    @classmethod
    def load(cls, path: Path) -> ItemSimilarityRecommender:
        with np.load(path, allow_pickle=False) as arrays:
            meta = json.loads(str(arrays["metadata"]))
            if meta["schema_version"] != 1:
                raise ValueError("Unsupported item similarity model version")
            matrices = [sparse.csr_matrix(
                tuple(arrays[f"{name}_{field}"] for field in ("data", "indices", "indptr")),
                shape=tuple(arrays[f"{name}_shape"]),
            ) for name in ("history", "similarity")]
            return cls(arrays["items"], meta["users"], *matrices,
                       meta["signal"], meta["neighbors"])
