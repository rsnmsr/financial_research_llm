import httpx
from fastapi import APIRouter, HTTPException

from app.core.config import settings

router = APIRouter(prefix="/health", tags=["health"])


@router.get("")
def health() -> dict[str, str]:
    qdrant_url = f"http://{settings.qdrant_host}:{settings.qdrant_port}/readyz"

    try:
        response = httpx.get(qdrant_url, timeout=3.0)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Qdrant is unavailable: {exc}",
        ) from exc

    return {"status": "ok", "qdrant": "ready"}