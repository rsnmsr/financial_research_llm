from fastapi import APIRouter, Depends

from app.api.routes import documents, health, query
from app.core.security import require_api_access

router = APIRouter()
router.include_router(health.router)
router.include_router(
    documents.router,
    dependencies=[Depends(require_api_access)],
)
router.include_router(
    query.router,
    dependencies=[Depends(require_api_access)],
)