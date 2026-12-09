from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from app.api.router import router
from app.services.document_worker import DocumentWorker


@asynccontextmanager
async def lifespan(_app: FastAPI):
    del _app
    worker = DocumentWorker()
    worker.start()
    yield
    worker.stop()

app = FastAPI(
    title="Financial Research Copilot",
    version="1.0.0",
    lifespan=lifespan,
)
app.include_router(router)

FRONTEND_INDEX = Path(__file__).resolve().parents[2] / "frontend" / "index.html"


@app.get("/", include_in_schema=False)
def frontend():
    return FileResponse(FRONTEND_INDEX)


@app.get("/app.js", include_in_schema=False)
def frontend_script():
    return FileResponse(FRONTEND_INDEX.with_name("app.js"), media_type="text/javascript")