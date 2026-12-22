from uuid import UUID

import structlog
from sqlalchemy.orm import Session
from dataclasses import dataclass
from typing import Literal

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from typing_extensions import NotRequired, TypedDict
from app.schemas.answer import AnswerCitation, AnswerRequest, AnswerResponse
from app.schemas.search import SearchRequest, SearchResult
from app.services.answer_prompt import build_grounded_answer_prompt
from app.services.answer_provider import AnswerProvider
from app.services.embedding_provider import EmbeddingProvider
from app.services.semantic_search import search_workspace
from opentelemetry import trace

INSUFFICIENT_CONTEXT_MESSAGE = (
    "The provided documents do not contain enough "
    "information to answer this question."
)
MINIMUM_ANSWER_SOURCE_SCORE = 0.30

logger = structlog.get_logger(__name__)
tracer = trace.get_tracer(__name__)


class InvalidGeneratedAnswer(ValueError):
    pass

class AnswerState(TypedDict):
    request: AnswerRequest
    sources: NotRequired[list[SearchResult]]
    response: NotRequired[AnswerResponse]
    retry_citations: NotRequired[bool]


@dataclass(frozen=True)
class AnswerContext:
    session: Session
    workspace_id: UUID
    embedding_provider: EmbeddingProvider
    answer_provider: AnswerProvider


def _retrieve_answer_sources(
    session: Session,
    workspace_id: UUID,
    answer_request: AnswerRequest,
    embedding_provider: EmbeddingProvider,
) -> list[SearchResult]:
    search_request = SearchRequest(
        query=answer_request.query,
        limit=answer_request.limit,
    )
    retrieved_sources = search_workspace(
        session,
        workspace_id,
        search_request,
        embedding_provider,
    )
    qualifying_sources = [
        source
        for source in retrieved_sources
        if source.score >= MINIMUM_ANSWER_SOURCE_SCORE
    ]

    if not qualifying_sources:
        logger.info(
            "answer_insufficient_evidence",
            workspace_id=str(workspace_id),
            retrieved_count=len(retrieved_sources),
            best_score=max(
                (source.score for source in retrieved_sources),
                default=None,
            ),
            minimum_score=MINIMUM_ANSWER_SOURCE_SCORE,
        )

    return qualifying_sources


def answer_workspace(
    session: Session,
    workspace_id: UUID,
    answer_request: AnswerRequest,
    embedding_provider: EmbeddingProvider,
    answer_provider: AnswerProvider,
) -> AnswerResponse:
    result = _answer_graph.invoke(
        {"request": answer_request},
        context=AnswerContext(
            session=session,
            workspace_id=workspace_id,
            embedding_provider=embedding_provider,
            answer_provider=answer_provider,
        ),
    )
    return result["response"]


def _generate_grounded_answer(
    answer_request: AnswerRequest,
    sources: list[SearchResult],
    answer_provider: AnswerProvider,
    retry_citations: bool = False,
) -> AnswerResponse:
    prompt = build_grounded_answer_prompt(
        answer_request.query,
        sources,
    )
    if retry_citations:
        allowed_ids = ", ".join(
            f"S{index}" for index in range(1, len(sources) + 1)
        )
        prompt = (
            "The previous answer used invalid citations. "
            f"Use only these source IDs: {allowed_ids}.\n\n"
            f"{prompt}"
        )
    generated_answer = answer_provider.generate(prompt)

    source_map = {
        f"S{index}": source
        for index, source in enumerate(sources, start=1)
    }

    if generated_answer.insufficient_context:
        return AnswerResponse(
            answer=INSUFFICIENT_CONTEXT_MESSAGE,
            citations=[],
            insufficient_context=True,
        )

    citation_ids = generated_answer.citation_ids

    if not citation_ids:
        raise InvalidGeneratedAnswer(
            "supported answers require at least one citation"
        )

    if len(set(citation_ids)) != len(citation_ids):
        raise InvalidGeneratedAnswer("citation IDs must be unique")

    unknown_ids = [
        source_id
        for source_id in citation_ids
        if source_id not in source_map
    ]

    if unknown_ids:
        raise InvalidGeneratedAnswer(
            f"unknown citation IDs: {', '.join(unknown_ids)}"
        )

    citations = []

    for source_id in citation_ids:
        source = source_map[source_id]
        citations.append(
            AnswerCitation(
                source_id=source_id,
                chunk_id=source.chunk_id,
                document_id=source.document_id,
                chunk_index=source.chunk_index,
                content=source.content,
                score=source.score,
            )
        )

    return AnswerResponse(
        answer=generated_answer.answer,
        citations=citations,
        insufficient_context=False,
    )


def _retrieve_node(
    state: AnswerState,
    runtime: Runtime[AnswerContext],
) -> dict[str, list[SearchResult]]:
    context = runtime.context

    with tracer.start_as_current_span("answer.retrieve") as span:
        sources = _retrieve_answer_sources(
            context.session,
            context.workspace_id,
            state["request"],
            context.embedding_provider,
        )
        span.set_attribute("answer.qualifying_source_count", len(sources))

    return {"sources": sources}


def _route_after_retrieval(
    state: AnswerState,
) -> Literal["generate", "refuse"]:
    return "generate" if state["sources"] else "refuse"


def _generate_node(
    state: AnswerState,
    runtime: Runtime[AnswerContext],
) -> dict[str, AnswerResponse | bool]:
    is_retry = state.get("retry_citations", False)

    with tracer.start_as_current_span(
        "answer.generate",
        record_exception=False,
        set_status_on_exception=False,
    ) as span:
        span.set_attribute("answer.generation_attempt", 2 if is_retry else 1)

        try:
            response = _generate_grounded_answer(
                state["request"],
                state["sources"],
                runtime.context.answer_provider,
                retry_citations=is_retry,
            )
        except InvalidGeneratedAnswer:
            span.set_attribute("answer.outcome", "invalid_citations")
            if is_retry:
                raise
            return {"retry_citations": True}

        span.set_attribute(
            "answer.outcome",
            "insufficient_context" if response.insufficient_context else "answered",
        )
        span.set_attribute("answer.citation_count", len(response.citations))
        return {"response": response}


def _route_after_generation(
    state: AnswerState,
) -> Literal["generate", "__end__"]:
    return END if "response" in state else "generate"


def _refuse_node(state: AnswerState) -> dict[str, AnswerResponse]:
    return {
        "response": AnswerResponse(
            answer=INSUFFICIENT_CONTEXT_MESSAGE,
            citations=[],
            insufficient_context=True,
        )
    }


builder = StateGraph(AnswerState, context_schema=AnswerContext)
builder.add_node("retrieve", _retrieve_node)
builder.add_node("generate", _generate_node)
builder.add_node("refuse", _refuse_node)

builder.add_edge(START, "retrieve")
builder.add_conditional_edges("retrieve", _route_after_retrieval)
builder.add_conditional_edges("generate", _route_after_generation)
builder.add_edge("refuse", END)

_answer_graph = builder.compile()