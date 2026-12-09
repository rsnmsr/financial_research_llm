import logging

from fastapi import APIRouter, HTTPException, status

from app.core.config import settings
from app.schemas.query import QueryRequest, QueryResponse
from app.services.research import ResearchService

router = APIRouter(prefix="/query", tags=["query"])
logger = logging.getLogger(__name__)


@router.post("", response_model=QueryResponse)
def ask_question(request: QueryRequest) -> QueryResponse:
    try:
        return ResearchService().ask(
            question=request.question,
            limit=request.limit or settings.retrieval_limit,
            document_id=request.document_id,
        )
    except Exception as exc:
        logger.exception("Research query failed")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The question could not be answered. Check the configured model and vector database.",
        ) from exc