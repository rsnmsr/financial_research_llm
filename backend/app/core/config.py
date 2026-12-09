from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Financial Research Copilot"
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    collection_name: str = "financial_docs"
    openai_api_key: SecretStr
    app_api_key: SecretStr | None = None
    openai_model: str
    openai_embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = 1536
    embedding_batch_size: int = 50
    retrieval_limit: int = 6
    retrieval_score_threshold: float = 0.2
    max_upload_size_bytes: int = 25 * 1024 * 1024
    chunk_size: int = 3_000
    chunk_overlap: int = 300
    data_dir: Path = Path(__file__).resolve().parents[3] / "data"
    worker_poll_seconds: float = 1.0

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[1] / ".env",
        extra="ignore"
    )


settings = Settings()