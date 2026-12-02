from evals.metrics import (
    hit_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)


def test_retrieval_metrics_measure_ranked_results():
    retrieved = [
        "cake_recipe",
        "password_reset",
        "vacation_policy",
    ]

    expected = [
        "password_reset",
        "account_security",
    ]

    assert hit_at_k(
        retrieved,
        expected,
        k=1,
    ) == 0.0

    assert hit_at_k(
        retrieved,
        expected,
        k=2,
    ) == 1

    assert precision_at_k(
        retrieved,
        expected,
        k=2,
    ) == 0.5

    assert recall_at_k(
        retrieved,
        expected,
        k=2,
    ) == 0.5

    assert reciprocal_rank(
        retrieved,
        expected,
    ) == 0.5

def test_retrieval_metrics_return_zero_without_relevant_results():
    retrieved = [
        "cake_recipe",
        "vacation_policy",
    ]

    expected = [
        "password_reset",
    ]

    assert hit_at_k(
        retrieved,
        expected,
        k=2,
    ) == 0.0

    assert precision_at_k(
        retrieved,
        expected,
        k=2,
    ) == 0.0

    assert recall_at_k(
        retrieved,
        expected,
        k=2,
    ) == 0.0

    assert reciprocal_rank(
        retrieved,
        expected,
    ) == 0.0