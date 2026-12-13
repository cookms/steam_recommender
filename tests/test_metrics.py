"""Ranking metrics with hand-computed examples, including truncated/empty lists."""

import math

import pytest

from steam_recommender.evaluation.metrics import (
    average_precision_at_k,
    hit_rate_at_k,
    map_at_k,
    ndcg_at_k,
    precision_at_k,
    ranking_metrics,
    recall_at_k,
)


def test_hand_computed_ranked_hits():
    ranking, relevant = [1, 3, 2], {1, 2, 4}
    assert precision_at_k(ranking, relevant, 3) == pytest.approx(2/3)
    assert recall_at_k(ranking, relevant, 3) == pytest.approx(2/3)
    assert hit_rate_at_k(ranking, relevant, 3) == 1
    assert ndcg_at_k(ranking, relevant, 3) == pytest.approx(1.5/(1+1/math.log2(3)+.5))
    assert average_precision_at_k(ranking, relevant, 3) == pytest.approx(5/9)
    assert average_precision_at_k(ranking, relevant, 2) == .5
    assert ndcg_at_k(ranking, relevant, 2) == pytest.approx(1/(1+1/math.log2(3)))


def test_short_ranking_fixed_precision_denominator_and_ideal_gain():
    metrics = ranking_metrics([1], {1, 2}, 5)
    assert metrics["precision"] == .2
    assert metrics["recall"] == .5
    assert metrics["map"] == .5
    assert metrics["ndcg"] == pytest.approx(1/(1+1/math.log2(3)))


def test_map_is_macro_average_and_ap_uses_minimum_k_denominator():
    assert average_precision_at_k([1, 2], {1, 2, 3, 4}, 2) == 1
    assert map_at_k([[1, 2], [3, 4]], [{1, 2}, {9}], 2) == .5


@pytest.mark.parametrize("ranking,truth", [([], {1}), ([1], set()), ([2, 3], {1})])
def test_empty_or_missed_truth_is_zero(ranking, truth):
    assert all(value == 0 for value in ranking_metrics(ranking, truth, 3).values())


@pytest.mark.parametrize("k", [0, -1, True, 1.5])
def test_invalid_k(k):
    with pytest.raises(ValueError):
        ranking_metrics([1], {1}, k)


def test_duplicates_and_empty_macro_population_rejected():
    with pytest.raises(ValueError, match="unique"):
        ranking_metrics([1, 1], {1}, 2)
    with pytest.raises(ValueError):
        map_at_k([], [], 5)
    with pytest.raises(ValueError):
        map_at_k([[1]], [], 5)
