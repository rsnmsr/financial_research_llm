import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Generator
from uuid import uuid4

from app.core.config import settings
from app.schemas.documents import DocumentJob, DocumentStatus


class DocumentJobNotFoundError(Exception):
    pass


class DocumentJobStore:
    def __init__(self, database_path: Path | None = None) -> None:
        self.database_path = database_path or settings.data_dir / "documents.sqlite3"
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def create(
        self,
        filename: str,
        page_start: int | None = None,
        page_end: int | None = None,
    ) -> DocumentJob:
        now = datetime.now(timezone.utc).isoformat()
        job = DocumentJob(
            document_id=str(uuid4()),
            filename=filename,
            status=DocumentStatus.QUEUED,
            page_start=page_start,
            page_end=page_end,
            created_at=datetime.fromisoformat(now),
            updated_at=datetime.fromisoformat(now),
        )
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO document_jobs (
                    document_id, filename, status, page_start, page_end,
                    created_at, updated_at, chunks, error
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                self._values(job),
            )
        return job

    def get(self, document_id: str) -> DocumentJob:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM document_jobs WHERE document_id = ?",
                (document_id,),
            ).fetchone()
        if row is None:
            raise DocumentJobNotFoundError(document_id)
        return self._to_job(row)

    def list(self) -> list[DocumentJob]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM document_jobs ORDER BY created_at DESC"
            ).fetchall()
        return [self._to_job(row) for row in rows]

    def update(
        self,
        document_id: str,
        *,
        status: DocumentStatus | None = None,
        chunks: int | None = None,
        error: str | None = None,
    ) -> DocumentJob:
        job = self.get(document_id)
        update = {
            "status": status if status is not None else job.status,
            "chunks": chunks if chunks is not None else job.chunks,
            "updated_at": datetime.now(timezone.utc),
            "error": error,
        }
        updated = job.model_copy(update=update)
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE document_jobs
                SET status = ?, updated_at = ?, chunks = ?, error = ?
                WHERE document_id = ?
                """,
                (
                    updated.status.value,
                    updated.updated_at.isoformat(),
                    updated.chunks,
                    updated.error,
                    document_id,
                ),
            )
            if cursor.rowcount == 0:
                raise DocumentJobNotFoundError(document_id)
        return updated

    def claim_next(self) -> DocumentJob | None:
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                """
                SELECT * FROM document_jobs
                WHERE status = ?
                ORDER BY created_at
                LIMIT 1
                """,
                (DocumentStatus.QUEUED.value,),
            ).fetchone()
            if row is None:
                return None
            document_id = str(row["document_id"])
            updated_at = datetime.now(timezone.utc).isoformat()
            connection.execute(
                """
                UPDATE document_jobs
                SET status = ?, updated_at = ?, error = NULL
                WHERE document_id = ?
                """,
                (DocumentStatus.EXTRACTING.value, updated_at, document_id),
            )
        return self.get(document_id)

    def recover_interrupted(self) -> int:
        active = (
            DocumentStatus.EXTRACTING.value,
            DocumentStatus.CHUNKING.value,
            DocumentStatus.EMBEDDING.value,
            DocumentStatus.INDEXING.value,
        )
        with self._connect() as connection:
            placeholders = ", ".join("?" for _ in active)
            cursor = connection.execute(
                f"""
                UPDATE document_jobs
                SET status = ?, updated_at = ?, error = NULL
                WHERE status IN ({placeholders})
                """,
                (
                    DocumentStatus.QUEUED.value,
                    datetime.now(timezone.utc).isoformat(),
                    *active,
                ),
            )
            return cursor.rowcount

    def requeue(self, document_id: str) -> DocumentJob:
        job = self.get(document_id)
        if job.status in {
            DocumentStatus.QUEUED,
            DocumentStatus.EXTRACTING,
            DocumentStatus.CHUNKING,
            DocumentStatus.EMBEDDING,
            DocumentStatus.INDEXING,
        }:
            return job
        return self.update(
            document_id,
            status=DocumentStatus.QUEUED,
            chunks=0,
        )

    def delete(self, document_id: str) -> None:
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM document_jobs WHERE document_id = ?",
                (document_id,),
            )
            if cursor.rowcount == 0:
                raise DocumentJobNotFoundError(document_id)

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS document_jobs (
                    document_id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    status TEXT NOT NULL,
                    page_start INTEGER,
                    page_end INTEGER,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    chunks INTEGER NOT NULL DEFAULT 0,
                    error TEXT
                )
                """
            )
        self._migrate_json_jobs()

    def _migrate_json_jobs(self) -> None:
        legacy_dir = self.database_path.parent / "jobs"
        for path in legacy_dir.glob("*.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                job = DocumentJob.model_validate(data)
                with self._connect() as connection:
                    connection.execute(
                        """
                        INSERT OR IGNORE INTO document_jobs (
                            document_id, filename, status, page_start, page_end,
                            created_at, updated_at, chunks, error
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        self._values(job),
                    )
            except (OSError, ValueError):
                continue

    @contextmanager
    def _connect(self) -> Generator[sqlite3.Connection, None, None]:
        connection = sqlite3.connect(
            self.database_path,
            timeout=30,
            isolation_level=None,
        )
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            if connection.in_transaction:
                connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    @staticmethod
    def _values(job: DocumentJob) -> tuple[object, ...]:
        return (
            job.document_id,
            job.filename,
            job.status.value,
            job.page_start,
            job.page_end,
            job.created_at.isoformat(),
            job.updated_at.isoformat(),
            job.chunks,
            job.error,
        )

    @staticmethod
    def _to_job(row: sqlite3.Row) -> DocumentJob:
        return DocumentJob(
            document_id=row["document_id"],
            filename=row["filename"],
            status=DocumentStatus(row["status"]),
            page_start=row["page_start"],
            page_end=row["page_end"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            chunks=row["chunks"],
            error=row["error"],
        )
