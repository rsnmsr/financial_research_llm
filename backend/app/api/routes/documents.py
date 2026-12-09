from pathlib import Path
import re
import shutil

from fastapi import APIRouter, Form, HTTPException, UploadFile, status

from app.core.config import settings
from app.schemas.documents import DocumentJob, UploadDocumentResponse
from app.services.document_jobs import DocumentJobNotFoundError, DocumentJobStore
from app.services.qdrant import QdrantService

router = APIRouter(prefix="/documents", tags=["documents"])

ALLOWED_FILENAME = re.compile(r"^[\w .()\-]+\.pdf$", re.IGNORECASE)


@router.post(
    "",
    response_model=UploadDocumentResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_document(
    file: UploadFile,
    page_start: int | None = Form(default=None, ge=1),
    page_end: int | None = Form(default=None, ge=1),
) -> UploadDocumentResponse:
    if page_start is not None and page_end is not None and page_end < page_start:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="End page must be greater than or equal to start page",
        )
    filename = Path(file.filename or "").name
    if not filename or not ALLOWED_FILENAME.fullmatch(filename):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF filenames are accepted",
        )
    if file.content_type not in {"application/pdf", "application/octet-stream"}:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="The uploaded file must be a PDF",
        )

    content = await file.read(settings.max_upload_size_bytes + 1)
    await file.close()
    if len(content) > settings.max_upload_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="The PDF exceeds the configured upload limit",
        )
    if not content.startswith(b"%PDF-"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The uploaded content is not a valid PDF",
        )
    if b"%%EOF" not in content[-4096:]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The PDF appears incomplete or truncated. Please upload the file again.",
        )

    jobs = DocumentJobStore()
    job = jobs.create(
        filename,
        page_start=page_start,
        page_end=page_end,
    )
    raw_dir = settings.data_dir / "raw" / job.document_id
    raw_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = raw_dir / filename
    pdf_path.write_bytes(content)
    return UploadDocumentResponse(
        document_id=job.document_id,
        filename=job.filename,
        status=job.status,
        page_start=job.page_start,
        page_end=job.page_end,
    )


@router.get("", response_model=list[DocumentJob])
def list_documents() -> list[DocumentJob]:
    return DocumentJobStore().list()


@router.get("/{document_id}", response_model=DocumentJob)
def get_document(document_id: str) -> DocumentJob:
    try:
        return DocumentJobStore().get(document_id)
    except DocumentJobNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        ) from exc


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: str) -> None:
    jobs = DocumentJobStore()
    try:
        job = jobs.get(document_id)
    except DocumentJobNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        ) from exc
    if job.status not in {
        "ready",
        "failed",
    }:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Wait until the current processing job finishes",
        )

    QdrantService().delete_document(document_id)
    document_dir = settings.data_dir / "raw" / document_id
    if document_dir.exists():
        shutil.rmtree(document_dir)
    jobs.delete(document_id)


@router.post("/{document_id}/reprocess", response_model=DocumentJob)
def reprocess_document(document_id: str) -> DocumentJob:
    jobs = DocumentJobStore()
    try:
        job = jobs.get(document_id)
    except DocumentJobNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        ) from exc
    if job.status not in {"ready", "failed"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The document is already being processed",
        )

    QdrantService().delete_document(document_id)
    return jobs.requeue(document_id)