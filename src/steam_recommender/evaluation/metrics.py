"""Binary ranking metrics; missing recommendations occupy unretrieved positions.

Precision divides by K even for a short ranking. AP@K divides by min(K, number
of relevant items); MAP@K is the macro average of that per-user AP. Empty truth
returns zero for individual users. An empty evaluation population is undefined.
Unjudged recommendations are non-hits, not explicit negative training labels.
"""

from __future__ import annotations

import math
from collections.abc import Hashable, Iterable, Sequence

METRIC_NAMES = ("precision", "recall", "hit_rate", "ndcg", "map")


def ranking_metrics(
    recommendations: Sequence[Hashable], relevant: Iterable[Hashable], k: int,
) -> dict[str, float]:
    """Score a unique ordered ranking against unique binary relevant items."""
    if type(k) is not int or k < 1:
        raise ValueError("K must be a positive integer")
    if len(set(recommendations)) != len(recommendations):
        raise ValueError("Recommendations must be unique")
    truth = set(relevant)
    if not truth:
        return dict.fromkeys(METRIC_NAMES, 0.0)
    hits = [item in truth for item in recommendations[:k]]
    hit_count = sum(hits)
    dcg = math.fsum(hit / math.log2(rank + 2) for rank, hit in enumerate(hits))
    ideal = math.fsum(1 / math.log2(rank + 2) for rank in range(min(k, len(truth))))
    cumulative = 0
    precisions = []
    for rank, hit in enumerate(hits, start=1):
        cumulative += hit
        if hit:
            precisions.append(cumulative / rank)
    return {
        "precision": hit_count / k,
        "recall": hit_count / len(truth),
        "hit_rate": float(hit_count > 0),
        "ndcg": dcg / ideal,
        "map": math.fsum(precisions) / min(k, len(truth)),
    }


def precision_at_k(recommendations, relevant, k: int) -> float:
    return ranking_metrics(recommendations, relevant, k)["precision"]


def recall_at_k(recommendations, relevant, k: int) -> float:
    return ranking_metrics(recommendations, relevant, k)["recall"]


def hit_rate_at_k(recommendations, relevant, k: int) -> float:
    return ranking_metrics(recommendations, relevant, k)["hit_rate"]


def ndcg_at_k(recommendations, relevant, k: int) -> float:
    return ranking_metrics(recommendations, relevant, k)["ndcg"]


def average_precision_at_k(recommendations, relevant, k: int) -> float:
    return ranking_metrics(recommendations, relevant, k)["map"]


def map_at_k(rankings: Sequence[Sequence], truths: Sequence[Iterable], k: int) -> float:
    """Macro mean AP@K over users. Reject an empty population or mismatched input."""
    if len(rankings) != len(truths) or not rankings:
        raise ValueError("MAP requires matching nonempty rankings and truths")
    return math.fsum(
        average_precision_at_k(ranking, truth, k)
        for ranking, truth in zip(rankings, truths, strict=True)
    ) / len(rankings)
