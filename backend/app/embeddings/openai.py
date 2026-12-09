from collections.abc import Sequence

from openai import OpenAI

from app.core.config import settings


class OpenAIEmbeddingService:
    def __init__(self) -> None:
        self.client = OpenAI(
            api_key=settings.openai_api_key.get_secret_value(),
        )

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), settings.embedding_batch_size):
            batch = list(texts[start : start + settings.embedding_batch_size])
            response = self.client.embeddings.create(
                model=settings.openai_embedding_model,
                input=batch,
                dimensions=settings.embedding_dimensions,
            )
            vectors.extend(item.embedding for item in response.data)

        if len(vectors) != len(texts):
            raise RuntimeError("Embedding provider returned an incomplete response")
        if any(len(vector) != settings.embedding_dimensions for vector in vectors):
            raise ValueError("Embedding dimensions do not match the configured collection")
        return vectors
