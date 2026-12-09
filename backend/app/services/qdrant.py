import math
import re
from collections.abc import Sequence
from uuid import UUID, uuid5

from qdrant_client import QdrantClient, models

from app.core.config import settings
from app.ingestion.chunking import DocumentChunk
from app.schemas.query import Citation

TOKEN_PATTERN = re.compile(r"[a-z0-9%$.-]+", re.IGNORECASE)


class QdrantService:
    def __init__(self) -> None:
        self.client = QdrantClient(
            host=settings.qdrant_host,
            port=settings.qdrant_port,
        )

    def ensure_collection(self) -> None:
        if self.client.collection_exists(settings.collection_name):
            return
        self.client.create_collection(
            collection_name=settings.collection_name,
            vectors_config=models.VectorParams(
                size=settings.embedding_dimensions,
                distance=models.Distance.COSINE,
            ),
        )

    def upsert_document(
        self,
        document_id: str,
        filename: str,
        chunks: Sequence[DocumentChunk],
        vectors: Sequence[Sequence[float]],
    ) -> None:
        if len(chunks) != len(vectors):
            raise ValueError("Every chunk must have exactly one embedding")

        namespace = UUID(document_id)
        points = [
            models.PointStruct(
                id=uuid5(namespace, str(chunk["chunk_index"])),
                vector=list(vector),
                payload={
                    "document_id": document_id,
                    "filename": filename,
                    "page": chunk["page"],
                    "chunk_index": chunk["chunk_index"],
                    "text": chunk["text"],
                },
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]
        self.client.upsert(
            collection_name=settings.collection_name,
            points=points,
            wait=True,
        )

    def search(
        self,
        question: str,
        vector: Sequence[float],
        limit: int,
        document_id: str | None = None,
    ) -> list[Citation]:
        query_filter = None
        if document_id:
            query_filter = models.Filter(
                must=[
                    models.FieldCondition(
                        key="document_id",
                        match=models.MatchValue(value=document_id),
                    )
                ]
            )

        semantic_response = self.client.query_points(
            collection_name=settings.collection_name,
            query=list(vector),
            query_filter=query_filter,
            limit=max(limit * 4, 20),
            score_threshold=settings.retrieval_score_threshold,
            with_payload=True,
        )
        semantic = [
            self._citation(point.payload, float(point.score))
            for point in semantic_response.points
            if point.payload
        ]
        lexical = self._lexical_search(question, limit=max(limit * 4, 20), query_filter=query_filter)
        fused = self._reciprocal_rank_fusion(semantic, lexical)
        return self._rerank(question, fused, limit)

    def _lexical_search(
        self,
        question: str,
        limit: int,
        query_filter: models.Filter | None,
    ) -> list[Citation]:
        records: list[models.Record] = []
        offset = None
        while True:
            batch, offset = self.client.scroll(
                collection_name=settings.collection_name,
                scroll_filter=query_filter,
                limit=256,
                offset=offset,
                with_payload=True,
                with_vectors=False,
            )
            records.extend(batch)
            if offset is None:
                break

        tokenized = [
            self._tokens(str(record.payload.get("text", "")))
            for record in records
            if record.payload
        ]
        query_terms = self._tokens(question)
        if not query_terms or not tokenized:
            return []

        average_length = sum(map(len, tokenized)) / len(tokenized)
        document_frequencies: dict[str, int] = {}
        for tokens in tokenized:
            for term in set(tokens):
                document_frequencies[term] = document_frequencies.get(term, 0) + 1

        scored: list[tuple[float, models.Record]] = []
        for record, tokens in zip(
            (record for record in records if record.payload),
            tokenized,
            strict=True,
        ):
            frequencies: dict[str, int] = {}
            for term in tokens:
                frequencies[term] = frequencies.get(term, 0) + 1
            score = 0.0
            for term in set(query_terms):
                frequency = frequencies.get(term, 0)
                if frequency == 0:
                    continue
                inverse_frequency = math.log(
                    1
                    + (len(tokenized) - document_frequencies[term] + 0.5)
                    / (document_frequencies[term] + 0.5)
                )
                denominator = frequency + 1.2 * (
                    1 - 0.75 + 0.75 * len(tokens) / average_length
                )
                score += inverse_frequency * frequency * 2.2 / denominator
            if score > 0:
                scored.append((score, record))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            self._citation(record.payload, score)
            for score, record in scored[:limit]
            if record.payload
        ]

    @staticmethod
    def _reciprocal_rank_fusion(
        semantic: list[Citation],
        lexical: list[Citation],
    ) -> list[Citation]:
        scores: dict[tuple[str, int, int], float] = {}
        citations: dict[tuple[str, int, int], Citation] = {}
        for results in (semantic, lexical):
            for rank, citation in enumerate(results, start=1):
                key = (citation.document_id, citation.page, hash(citation.text))
                scores[key] = scores.get(key, 0.0) + 1 / (60 + rank)
                citations.setdefault(key, citation)
        return [
            citations[key].model_copy(update={"score": score})
            for key, score in sorted(scores.items(), key=lambda item: item[1], reverse=True)
        ]

    def _rerank(
        self,
        question: str,
        citations: list[Citation],
        limit: int,
    ) -> list[Citation]:
        query_terms = set(self._tokens(question))
        reranked = []
        for citation in citations:
            passage_terms = set(self._tokens(citation.text))
            overlap = len(query_terms & passage_terms) / max(len(query_terms), 1)
            exact_phrase_bonus = 0.2 if question.lower() in citation.text.lower() else 0.0
            reranked.append(
                citation.model_copy(
                    update={"score": citation.score + overlap * 0.05 + exact_phrase_bonus}
                )
            )
        return sorted(reranked, key=lambda item: item.score, reverse=True)[:limit]

    @staticmethod
    def _tokens(text: str) -> list[str]:
        return TOKEN_PATTERN.findall(text.lower())

    @staticmethod
    def _citation(payload: dict[str, object], score: float) -> Citation:
        return Citation(
            document_id=str(payload["document_id"]),
            filename=str(payload["filename"]),
            page=int(payload["page"]),
            score=score,
            text=str(payload["text"]),
        )

    def delete_document(self, document_id: str) -> None:
        if not self.client.collection_exists(settings.collection_name):
            return
        self.client.delete(
            collection_name=settings.collection_name,
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="document_id",
                            match=models.MatchValue(value=document_id),
                        )
                    ]
                )
            ),
            wait=True,
        )
