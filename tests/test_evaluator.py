"""Leakage, unreachable targets, short lists, and deployment candidate semantics."""

import pytest

from steam_recommender.evaluation.evaluator import (
    CatalogOrderDummy,
    EvaluationCase,
    deployment_candidates,
    evaluate,
)


def test_macro_metrics_include_unreachable_targets_and_short_lists():
    catalog = frozenset({1, 2, 3})
    cases = [EvaluationCase("u1", frozenset({2}), frozenset({1})),
             EvaluationCase("u2", frozenset({99}), frozenset({1, 2}))]
    result = evaluate(CatalogOrderDummy(catalog), cases, catalog, [1, 5])
    assert result["users"] == 2
    assert result["targets_outside_training_catalog"] == 1
    assert result["users_with_unreachable_targets"] == 1
    assert result["short_recommendation_lists_at_max_k"] == 2
    assert result["metrics"]["1"]["recall"] == .5
    assert result["metrics"]["5"]["precision"] == .1
    assert result["metrics"]["5"]["map"] == .5


def test_full_ownership_exclusions_for_deployment_include_unplayed_and_holdouts():
    catalog = frozenset({1, 2, 3, 4, 5})
    train_owned = frozenset({1, 2})  # 2 is owned but never played.
    validation, test = 3, 4
    assert CatalogOrderDummy(catalog).recommend("u", 5, train_owned) == [3, 4, 5]
    assert deployment_candidates(catalog, train_owned | {validation, test}) == {5}


@pytest.mark.parametrize("ranking", [[1], [99], [2, 2], [2, 3, 4]])
def test_recommender_contract_violations_rejected(ranking):
    class Broken:
        def recommend(self, user_id, k, excluded):
            return ranking

    with pytest.raises(ValueError):
        evaluate(Broken(), [EvaluationCase("u", frozenset({2}), frozenset({1}))], {1, 2, 3}, [2])


def test_invalid_truth_duplicate_users_and_undefined_empty_population():
    model = CatalogOrderDummy({1, 2})
    for truth in [frozenset(), frozenset({1})]:
        with pytest.raises(ValueError):
            evaluate(model, [EvaluationCase("u", truth, frozenset({1}))], {1, 2}, [1])
    case = EvaluationCase("u", frozenset({2}), frozenset({1}))
    with pytest.raises(ValueError, match="unique users"):
        evaluate(model, [case, case], {1, 2}, [1])
    empty = evaluate(model, [], {1, 2}, [1])
    assert empty["users"] == 0
    assert all(value is None for value in empty["metrics"]["1"].values())
