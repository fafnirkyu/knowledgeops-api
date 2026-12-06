import asyncio

import pytest
from ragas import SingleTurnSample
from ragas.metrics import (
    IDBasedContextPrecision,
    IDBasedContextRecall,
)

from evals.metrics import (
    precision_at_k,
    recall_at_k,
)


def test_custom_retrieval_metrics_match_ragas():
    retrieved = [
        "cake_recipe",
        "password_reset",
        "account_security",
    ]
    expected = [
        "password_reset",
        "account_security",
    ]
    k = 2

    sample = SingleTurnSample(
        retrieved_context_ids=retrieved[:k],
        reference_context_ids=expected,
    )

    ragas_precision = asyncio.run(
        IDBasedContextPrecision().single_turn_ascore(
            sample
        )
    )
    ragas_recall = asyncio.run(
        IDBasedContextRecall().single_turn_ascore(
            sample
        )
    )

    custom_precision = precision_at_k(
        retrieved,
        expected,
        k=k,
    )
    custom_recall = recall_at_k(
        retrieved,
        expected,
        k=k,
    )

    assert custom_precision == pytest.approx(
        ragas_precision
    )
    assert custom_recall == pytest.approx(
        ragas_recall
    )
