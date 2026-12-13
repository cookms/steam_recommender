"""Full-catalog macro evaluation and candidate exclusion contracts."""

from __future__ import annotations

from collections.abc import Iterable, Sequence, Set
from dataclasses import dataclass
from typing import Protocol

from steam_recommender.evaluation.metrics import METRIC_NAMES, ranking_metrics


class RankingRecommender(Protocol):
    def recommend(self, user_id: str, k: int, excluded: Set[int]) -> Sequence[int]:
        """Return up to K unique catalog items, excluding observed history."""


@dataclass(frozen=True)
class EvaluationCase:
    user_id: str
    relevant: frozenset[int]
    train_owned: frozenset[int]


class CatalogOrderDummy:
    """No learned parameters: rank eligible applications by increasing app ID."""

    def __init__(self, catalog: Iterable[int]):
        self.catalog = tuple(sorted(set(catalog)))

    def recommend(self, user_id: str, k: int, excluded: Set[int]) -> list[int]:
        if type(k) is not int or k < 1:
            raise ValueError("K must be a positive integer")
        result = []
        for item in self.catalog:
            if item not in excluded:
                result.append(item)
                if len(result) == k:
                    break
        return result


def deployment_candidates(catalog: Iterable[int], observed_owned: Set[int]) -> frozenset[int]:
    """New-to-user mode excludes the full library, including unplayed/held-out games.

    Snapshot held-out positives cannot measure this mode: all belong to that
    library. This helper deliberately does not return snapshot ranking metrics.
    """
    return frozenset(catalog).difference(observed_owned)


def evaluate(
    recommender: RankingRecommender, cases: Iterable[EvaluationCase],
    catalog: Set[int], k_values: Sequence[int], include_coverage: bool = False,
) -> dict:
    """Macro metrics over all cases, including targets outside the training catalog.

    Validation and test pass their own relevant sets but the same train-owned
    exclusions. Hidden positives in the other stage stay unobserved distractors.
    """
    if not k_values or any(type(k) is not int or k < 1 for k in k_values):
        raise ValueError("K values must be nonempty positive integers")
    k_values = sorted(set(k_values))
    totals = {k: dict.fromkeys(METRIC_NAMES, 0.0) for k in k_values}
    users = targets = unreachable = cold_users = short_lists = 0
    seen_users = set()
    recommended = {k: set() for k in k_values} if include_coverage else {}
    for case in cases:
        if case.user_id in seen_users:
            raise ValueError("Evaluation cases must have unique users")
        seen_users.add(case.user_id)
        if not case.relevant or case.relevant & case.train_owned:
            raise ValueError("Held-out truth must be nonempty and disjoint from training ownership")
        ranking = list(recommender.recommend(case.user_id, max(k_values), case.train_owned))
        if len(ranking) > max(k_values) or len(set(ranking)) != len(ranking):
            raise ValueError("Recommender returned duplicate or too many items")
        if set(ranking) - catalog or set(ranking) & case.train_owned:
            raise ValueError("Recommender violated catalog or training-ownership exclusions")
        missing = len(case.relevant - catalog)
        unreachable += missing
        cold_users += missing > 0
        targets += len(case.relevant)
        users += 1
        short_lists += len(ranking) < max(k_values)
        for k in k_values:
            if include_coverage:
                recommended[k].update(ranking[:k])
            values = ranking_metrics(ranking, case.relevant, k)
            for name, value in values.items():
                totals[k][name] += value
    metrics = {
        str(k): {name: value / users if users else None for name, value in row.items()}
        for k, row in totals.items()
    }
    if include_coverage:
        for k in k_values:
            metrics[str(k)]["coverage"] = (
                (len(recommended[k]) / len(catalog) if catalog else 0.0) if users else None
            )
    return {
        "users": users, "held_out_positives": targets,
        "targets_outside_training_catalog": unreachable,
        "users_with_unreachable_targets": cold_users,
        "short_recommendation_lists_at_max_k": short_lists,
        "metrics": metrics,
    }
