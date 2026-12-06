import json
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import fmean
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.session import (
    create_db_engine,
    create_session_factory,
)
from app.models.workspace import Workspace
from app.repositories.document import create_document
from app.repositories.workspace import (
    create_workspace,
    delete_workspace,
)
from app.schemas.document import DocumentCreate
from app.schemas.search import SearchRequest
from app.schemas.workspace import WorkspaceCreate
from app.services.dependencies import get_embedding_provider
from app.services.document_processor import process_document
from app.services.embedding_provider import EmbeddingProvider
from app.services.semantic_search import search_workspace
from evals.metrics import (
    hit_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)
from evals.schemas import EvaluationCase, EvaluationDataset


DEFAULT_DATASET_PATH = (
    Path(__file__).resolve().parent
    / "datasets"
    / "baseline.json"
)
DEFAULT_EVALUATION_LIMIT = 2


def load_evaluation_dataset(
    path: Path = DEFAULT_DATASET_PATH,
) -> EvaluationDataset:
    dataset_json = path.read_text(
        encoding="utf-8",
    )

    return EvaluationDataset.model_validate_json(
        dataset_json
    )


def seed_evaluation_workspace(
    session: Session,
    dataset: EvaluationDataset,
    embedding_provider: EmbeddingProvider,
) -> tuple[Workspace, dict[UUID, str]]:
    workspace = create_workspace(
        session,
        WorkspaceCreate(
            name="RAG Evaluation",
            description=(
                "Temporary retrieval evaluation workspace"
            ),
        ),
    )

    source_ids_by_document_id: dict[UUID, str] = {}

    try:
        for evaluation_document in dataset.documents:
            document = create_document(
                session,
                workspace.id,
                DocumentCreate(
                    title=evaluation_document.title,
                    content=evaluation_document.content,
                    source_url=None,
                ),
            )

            process_document(
                session,
                document,
                embedding_provider=embedding_provider,
            )

            source_ids_by_document_id[document.id] = (
                evaluation_document.source_id
            )
    except Exception:
        delete_workspace(
            session,
            workspace,
        )
        raise

    return workspace, source_ids_by_document_id


def search_evaluation_case(
    session: Session,
    workspace_id: UUID,
    evaluation_case: EvaluationCase,
    embedding_provider: EmbeddingProvider,
    source_ids_by_document_id: dict[UUID, str],
    *,
    limit: int = DEFAULT_EVALUATION_LIMIT,
) -> tuple[list[str], list[float]]:
    search_request = SearchRequest(
        query=evaluation_case.query,
        limit=limit,
    )

    search_results = search_workspace(
        session,
        workspace_id,
        search_request,
        embedding_provider,
    )

    retrieved_source_ids = [
        source_ids_by_document_id[result.document_id]
        for result in search_results
    ]

    scores = [
        result.score
        for result in search_results
    ]

    return retrieved_source_ids, scores


@dataclass(frozen=True)
class RetrievalCaseResult:
    case_id: str
    answerable: bool
    retrieved_source_ids: list[str]
    scores: list[float]
    hit: float
    precision: float
    recall: float
    reciprocal_rank_score: float


def evaluate_retrieval_case(
    session: Session,
    workspace_id: UUID,
    evaluation_case: EvaluationCase,
    embedding_provider: EmbeddingProvider,
    source_ids_by_document_id: dict[UUID, str],
    *,
    limit: int = DEFAULT_EVALUATION_LIMIT,
) -> RetrievalCaseResult:
    retrieved_source_ids, scores = search_evaluation_case(
        session,
        workspace_id,
        evaluation_case,
        embedding_provider,
        source_ids_by_document_id,
        limit=limit,
    )

    expected_source_ids = evaluation_case.expected_source_ids

    return RetrievalCaseResult(
        case_id=evaluation_case.case_id,
        answerable=evaluation_case.answerable,
        retrieved_source_ids=retrieved_source_ids,
        scores=scores,
        hit=hit_at_k(
            retrieved_source_ids,
            expected_source_ids,
            k=limit,
        ),
        precision=precision_at_k(
            retrieved_source_ids,
            expected_source_ids,
            k=limit,
        ),
        recall=recall_at_k(
            retrieved_source_ids,
            expected_source_ids,
            k=limit,
        ),
        reciprocal_rank_score=reciprocal_rank(
            retrieved_source_ids,
            expected_source_ids,
        ),
    )


@dataclass(frozen=True)
class RetrievalSummary:
    total_cases: int
    answerable_cases: int
    mean_hit: float
    mean_precision: float
    mean_recall: float
    mean_reciprocal_rank: float


def summarize_retrieval_results(
    results: list[RetrievalCaseResult],
) -> RetrievalSummary:
    answerable_results = [
        result
        for result in results
        if result.answerable
    ]

    if not answerable_results:
        raise ValueError(
            "at least one answerable evaluation case is required"
        )

    return RetrievalSummary(
        total_cases=len(results),
        answerable_cases=len(answerable_results),
        mean_hit=fmean(
            result.hit
            for result in answerable_results
        ),
        mean_precision=fmean(
            result.precision
            for result in answerable_results
        ),
        mean_recall=fmean(
            result.recall
            for result in answerable_results
        ),
        mean_reciprocal_rank=fmean(
            result.reciprocal_rank_score
            for result in answerable_results
        ),
    )


def evaluate_retrieval_dataset(
    session: Session,
    workspace_id: UUID,
    dataset: EvaluationDataset,
    embedding_provider: EmbeddingProvider,
    source_ids_by_document_id: dict[UUID, str],
    *,
    limit: int = DEFAULT_EVALUATION_LIMIT,
) -> tuple[
    list[RetrievalCaseResult],
    RetrievalSummary,
]:
    case_results = [
        evaluate_retrieval_case(
            session,
            workspace_id,
            evaluation_case,
            embedding_provider,
            source_ids_by_document_id,
            limit=limit,
        )
        for evaluation_case in dataset.cases
    ]

    summary = summarize_retrieval_results(
        case_results
    )

    return case_results, summary


def run_retrieval_evaluation(
    dataset_path: Path = DEFAULT_DATASET_PATH,
    *,
    limit: int = DEFAULT_EVALUATION_LIMIT,
) -> tuple[
    list[RetrievalCaseResult],
    RetrievalSummary,
]:
    dataset = load_evaluation_dataset(
        dataset_path
    )

    settings = Settings()
    engine = create_db_engine(
        settings
    )

    try:
        session_factory = create_session_factory(
            engine
        )
        embedding_provider = get_embedding_provider()

        with session_factory() as session:
            workspace, source_id_mapping = (
                seed_evaluation_workspace(
                    session,
                    dataset,
                    embedding_provider,
                )
            )

            try:
                return evaluate_retrieval_dataset(
                    session,
                    workspace.id,
                    dataset,
                    embedding_provider,
                    source_id_mapping,
                    limit=limit,
                )
            finally:
                delete_workspace(
                    session,
                    workspace,
                )
    finally:
        engine.dispose()


def main() -> None:
    case_results, summary = run_retrieval_evaluation()

    output = {
        "cases": [
            asdict(case_result)
            for case_result in case_results
        ],
        "summary": asdict(summary),
    }

    print(
        json.dumps(
            output,
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()

