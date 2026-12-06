from collections.abc import Sequence


def hit_at_k(
    retrieved_source_ids: Sequence[str],
    expected_source_ids: Sequence[str],
    *,
    k: int,
) -> float:
    if k <= 0:
        raise ValueError(
            "k must be greater than zero"
        )

    expected = set(expected_source_ids)

    top_k = retrieved_source_ids[:k]

    return float(
        any(
            source_id in expected
            for source_id in top_k
        )
    )


def precision_at_k(
    retrieved_source_ids: Sequence[str],
    expected_source_ids: Sequence[str],
    *,
    k: int,
) -> float:
    if k <= 0:
        raise ValueError(
            "k must be greater than zero"
        )

    top_k = retrieved_source_ids[:k]

    if not top_k:
        return 0.0

    expected = set(expected_source_ids)

    relevant_count = sum(
        source_id in expected
        for source_id in top_k
    )

    return relevant_count / len(top_k)


def recall_at_k(
    retrieved_source_ids: Sequence[str],
    expected_source_ids: Sequence[str],
    *,
    k: int,
) -> float:
    if k <= 0:
        raise ValueError(
            "k must be greater than zero"
        )

    expected = set(expected_source_ids)

    if not expected:
        return 0.0

    retrieved = set(
        retrieved_source_ids[:k]
    )

    relevant_found = len(
        retrieved & expected
    )

    return relevant_found / len(expected)


def reciprocal_rank(
    retrieved_source_ids: Sequence[str],
    expected_source_ids: Sequence[str],
) -> float:
    expected = set(expected_source_ids)

    for rank, source_id in enumerate(
        retrieved_source_ids,
        start=1,
    ):
        if source_id in expected:
            return 1.0 / rank

    return 0.0