import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.core.config import settings
from app.ingestion.chunking import chunk_pages
from app.ingestion.pipeline import ingest_document
from app.schemas.documents import DocumentStatus
from app.schemas.query import Citation
from app.services.document_jobs import DocumentJobStore
from app.services.research import ResearchService


class FakeEmbeddingService:
    def __init__(self) -> None:
        self.inputs: list[str] = []

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.inputs = texts
        return [[0.0] * settings.embedding_dimensions for _ in texts]


class FakeQdrantService:
    def __init__(self) -> None:
        self.collection_created = False
        self.documents: list[dict[str, object]] = []

    def ensure_collection(self) -> None:
        self.collection_created = True

    def upsert_document(
        self,
        document_id: str,
        filename: str,
        chunks: list[dict[str, object]],
        vectors: list[list[float]],
    ) -> None:
        self.documents.append(
            {
                "document_id": document_id,
                "filename": filename,
                "chunks": chunks,
                "vectors": vectors,
            }
        )


class ChunkingTests(unittest.TestCase):
    def test_chunks_preserve_page_and_chunk_indexes(self) -> None:
        chunks = chunk_pages(
            [{"page": 7, "text": "First sentence. Second sentence. Third sentence."}],
            chunk_size=24,
            overlap=4,
        )

        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(chunk["page"] == 7 for chunk in chunks))
        self.assertEqual(
            [chunk["chunk_index"] for chunk in chunks],
            list(range(len(chunks))),
        )

    def test_rejects_invalid_overlap(self) -> None:
        with self.assertRaisesRegex(ValueError, "overlap"):
            chunk_pages([{"page": 1, "text": "text"}], chunk_size=10, overlap=10)


class ResearchServiceTests(unittest.TestCase):
    def test_returns_answer_and_citations_from_retrieved_chunks(self) -> None:
        embeddings = FakeEmbeddingService()
        citation = Citation(
            document_id="document-1",
            filename="report.pdf",
            page=4,
            score=0.91,
            text="Revenue increased by 12%.",
        )

        class VectorStore:
            def search(self, question, vector, limit, document_id):
                del question
                self.request = (vector, limit, document_id)
                return [citation]

        class Answers:
            def answer(self, question, citations):
                self.request = (question, citations)
                return "Revenue increased by 12% [1]."

        vector_store = VectorStore()
        answers = Answers()
        service = ResearchService(embeddings, vector_store, answers)

        result = service.ask("How much did revenue increase?", 4, "document-1")

        self.assertEqual(result.answer, "Revenue increased by 12% [1].")
        self.assertEqual(result.citations, [citation])
        self.assertEqual(vector_store.request[1:], (4, "document-1"))
        self.assertEqual(answers.request[0], "How much did revenue increase?")

    def test_does_not_call_chat_model_without_relevant_chunks(self) -> None:
        class EmptyVectorStore:
            def search(self, question, vector, limit, document_id):
                del question, vector, limit, document_id
                return []

        class Answers:
            def answer(self, question, citations):
                del question, citations
                raise AssertionError("Chat model should not be called")

        result = ResearchService(
            FakeEmbeddingService(),
            EmptyVectorStore(),
            Answers(),
        ).ask("Unknown question?", 6)

        self.assertEqual(result.citations, [])
        self.assertIn("could not find", result.answer)


class IngestionPipelineTests(unittest.TestCase):
    def test_jobs_are_claimed_and_recovered_durably(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            store = DocumentJobStore(Path(temporary_directory) / "jobs.sqlite3")
            job = store.create("durable.pdf")

            claimed = store.claim_next()

            self.assertIsNotNone(claimed)
            self.assertEqual(claimed.document_id, job.document_id)
            self.assertEqual(claimed.status, DocumentStatus.EXTRACTING)
            self.assertIsNone(store.claim_next())
            self.assertEqual(store.recover_interrupted(), 1)
            self.assertEqual(
                store.get(job.document_id).status,
                DocumentStatus.QUEUED,
            )

    def test_job_preserves_selected_page_range(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            original_data_dir = settings.data_dir
            settings.data_dir = Path(temporary_directory)
            try:
                job = DocumentJobStore().create(
                    "selected-pages.pdf",
                    page_start=4,
                    page_end=9,
                )
                stored = DocumentJobStore().get(job.document_id)

                self.assertEqual(stored.page_start, 4)
                self.assertEqual(stored.page_end, 9)
            finally:
                settings.data_dir = original_data_dir

    def test_completed_job_records_chunks_and_stored_document(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            original_data_dir = settings.data_dir
            settings.data_dir = Path(temporary_directory)
            try:
                job = DocumentJobStore().create("annual-report.pdf")
                embeddings = FakeEmbeddingService()
                qdrant = FakeQdrantService()

                with patch(
                    "app.ingestion.pipeline.extract_pages",
                    return_value=[
                        {
                            "page": 3,
                            "text": "Revenue increased during the reporting period.",
                        }
                    ],
                ):
                    ingest_document(
                        job.document_id,
                        Path(temporary_directory) / "annual-report.pdf",
                        embedding_service=embeddings,
                        qdrant_service=qdrant,
                    )

                completed = DocumentJobStore().get(job.document_id)
                self.assertEqual(completed.status, DocumentStatus.READY)
                self.assertEqual(completed.chunks, 1)
                self.assertTrue(qdrant.collection_created)
                self.assertEqual(qdrant.documents[0]["filename"], "annual-report.pdf")
                self.assertEqual(len(embeddings.inputs), 1)
            finally:
                settings.data_dir = original_data_dir

    def test_failure_does_not_expose_exception_message(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            original_data_dir = settings.data_dir
            settings.data_dir = Path(temporary_directory)
            try:
                job = DocumentJobStore().create("broken.pdf")
                with patch(
                    "app.ingestion.pipeline.extract_pages",
                    side_effect=RuntimeError("secret provider response"),
                ):
                    ingest_document(
                        job.document_id,
                        Path(temporary_directory) / "broken.pdf",
                    )

                failed = DocumentJobStore().get(job.document_id)
                self.assertEqual(failed.status, DocumentStatus.FAILED)
                self.assertNotIn("secret", failed.error or "")
            finally:
                settings.data_dir = original_data_dir


if __name__ == "__main__":
    unittest.main()
