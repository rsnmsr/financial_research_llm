import logging
import threading
from pathlib import Path

from app.core.config import settings
from app.ingestion.pipeline import ingest_document
from app.schemas.documents import DocumentStatus
from app.services.document_jobs import DocumentJobStore

logger = logging.getLogger(__name__)


class DocumentWorker:
    def __init__(self) -> None:
        self.jobs = DocumentJobStore()
        self.stop_event = threading.Event()
        self.thread = threading.Thread(
            target=self._run,
            name="document-ingestion-worker",
            daemon=True,
        )

    def start(self) -> None:
        recovered = self.jobs.recover_interrupted()
        if recovered:
            logger.info("Recovered %d interrupted document jobs", recovered)
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        self.thread.join(timeout=10)

    def _run(self) -> None:
        while not self.stop_event.is_set():
            job = self.jobs.claim_next()
            if job is None:
                self.stop_event.wait(settings.worker_poll_seconds)
                continue

            pdf_path = (
                Path(settings.data_dir)
                / "raw"
                / job.document_id
                / job.filename
            )
            if not pdf_path.is_file():
                self.jobs.update(
                    job.document_id,
                    status=DocumentStatus.FAILED,
                    error="The original uploaded PDF is missing",
                )
                continue
            ingest_document(job.document_id, pdf_path)
