from pathlib import Path

from evals.schemas import EvaluationDataset


DATASET_PATH = (
    Path(__file__).parent.parent
    / "evals"
    / "datasets"
    / "baseline.json"
)


def test_baseline_evaluation_dataset_is_consistent():
    dataset = EvaluationDataset.model_validate_json(
        DATASET_PATH.read_text(
            encoding="utf-8",
        )
    )

    source_ids = {
        document.source_id
        for document in dataset.documents
    }

    case_ids = {
        case.case_id
        for case in dataset.cases
    }

    assert len(source_ids) == len(
        dataset.documents
    )
    assert len(case_ids) == len(
        dataset.cases
    )

    for case in dataset.cases:
        assert set(
            case.expected_source_ids
        ) <= source_ids

        if case.answerable:
            assert case.expected_source_ids
            assert case.reference_answer is not None
        else:
            assert case.expected_source_ids == []
            assert case.reference_answer is None