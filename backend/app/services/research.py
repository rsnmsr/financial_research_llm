from app.embeddings.openai import OpenAIEmbeddingService
from app.llm.openai_chat import OpenAIAnswerService
from app.schemas.query import QueryResponse
from app.services.qdrant import QdrantService


class ResearchService:
    def __init__(
        self,
        embedding_service: OpenAIEmbeddingService | None = None,
        vector_store: QdrantService | None = None,
        answer_service: OpenAIAnswerService | None = None,
    ) -> None:
        self.embedding_service = embedding_service or OpenAIEmbeddingService()
        self.vector_store = vector_store or QdrantService()
        self.answer_service = answer_service or OpenAIAnswerService()

    def ask(
        self,
        question: str,
        limit: int,
        document_id: str | None = None,
    ) -> QueryResponse:
        question_vectors = self.embedding_service.embed([question])
        citations = self.vector_store.search(
            question=question,
            vector=question_vectors[0],
            limit=limit,
            document_id=document_id,
        )
        if not citations:
            return QueryResponse(
                answer=(
                    "I could not find sufficiently relevant information in the "
                    "indexed documents."
                ),
                citations=[],
            )

        answer = self.answer_service.answer(question, citations)
        return QueryResponse(answer=answer, citations=citations)
