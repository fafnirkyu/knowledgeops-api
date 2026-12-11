import structlog
from sqlalchemy.orm import Session

from app.models.document import Document, DocumentStatus
from app.repositories.document import transition_document_status
from app.repositories.document_chunk import create_document_chunks
from app.services.chunk_embedder import embed_chunks
from app.services.embedding_provider import EmbeddingProvider
from app.services.text_chunker import chunk_text


logger = structlog.get_logger(__name__)


def process_document(
    session: Session,
    document: Document,
    *,
    embedding_provider: EmbeddingProvider,
    chunk_size: int = 1000,
    overlap: int = 200,
) -> Document:
    logger.info(
        "document_processing_started",
        document_id=str(document.id),
        workspace_id=str(document.workspace_id),
    )

    transition_document_status(
        session,
        document,
        DocumentStatus.PROCESSING,
    )

    try:
        chunks = chunk_text(
            document.content,
            chunk_size=chunk_size,
            overlap=overlap,
        )

        embeddings = embed_chunks(
            provider=embedding_provider,
            chunks=chunks,
        )

        create_document_chunks(
            session,
            document,
            chunks,
            embeddings,
        )

    except Exception as error:
        session.rollback()

        error_message = (
            str(error).strip()
            or type(error).__name__
        )

        transition_document_status(
            session,
            document,
            DocumentStatus.FAILED,
            processing_error=error_message,
        )

        logger.exception(
            "document_processing_failed",
            document_id=str(document.id),
            error_type=type(error).__name__,
        )

        raise

    processed_document = transition_document_status(
        session,
        document,
        DocumentStatus.READY,
    )

    logger.info(
        "document_processing_completed",
        document_id=str(document.id),
        chunk_count=len(chunks),
    )

    return processed_document