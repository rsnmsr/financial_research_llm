import logging
from pathlib import Path

from app.core.config import settings
from app.embeddings.openai import OpenAIEmbeddingService
from app.ingestion.chunking import chunk_pages
from app.ingestion.pdf import InvalidPdfError, extract_pages
from app.schemas.documents import DocumentStatus
from app.services.document_jobs import DocumentJobStore
from app.services.qdrant import QdrantService

logger = logging.getLogger(__name__)


def ingest_document(
    document_id: str,
    pdf_path: Path,
    embedding_service: OpenAIEmbeddingService | None = None,
    qdrant_service: QdrantService | None = None,
) -> None:
    jobs = DocumentJobStore()
    try:
        jobs.update(document_id, status=DocumentStatus.EXTRACTING)
        job = jobs.get(document_id)
        pages = extract_pages(
            pdf_path,
            page_start=job.page_start,
            page_end=job.page_end,
        )

        jobs.update(document_id, status=DocumentStatus.CHUNKING)
        chunks = chunk_pages(
            pages,
            chunk_size=settings.chunk_size,
            overlap=settings.chunk_overlap,
        )

        jobs.update(document_id, status=DocumentStatus.EMBEDDING)
        embeddings = embedding_service or OpenAIEmbeddingService()
        vectors = embeddings.embed([chunk["text"] for chunk in chunks])

        jobs.update(document_id, status=DocumentStatus.INDEXING)
        vector_store = qdrant_service or QdrantService()
        vector_store.ensure_collection()
        job = jobs.get(document_id)
        vector_store.upsert_document(
            document_id=document_id,
            filename=job.filename,
            chunks=chunks,
            vectors=vectors,
        )
        jobs.update(
            document_id,
            status=DocumentStatus.READY,
            chunks=len(chunks),
        )
    except Exception as exc:
        logger.exception("Document ingestion failed for %s", document_id)
        current_stage = jobs.get(document_id).status.value
        error = (
            str(exc)
            if isinstance(exc, InvalidPdfError)
            else f"Ingestion failed during {current_stage}"
        )
        jobs.update(
            document_id,
            status=DocumentStatus.FAILED,
            error=error,
        )
