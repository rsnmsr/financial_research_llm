from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel


class DocumentStatus(StrEnum):
    QUEUED = "queued"
    EXTRACTING = "extracting"
    CHUNKING = "chunking"
    EMBEDDING = "embedding"
    INDEXING = "indexing"
    READY = "ready"
    FAILED = "failed"


class DocumentJob(BaseModel):
    document_id: str
    filename: str
    status: DocumentStatus
    page_start: int | None = None
    page_end: int | None = None
    created_at: datetime
    updated_at: datetime
    chunks: int = 0
    error: str | None = None


class UploadDocumentResponse(BaseModel):
    document_id: str
    filename: str
    status: DocumentStatus
    page_start: int | None = None
    page_end: int | None = None
