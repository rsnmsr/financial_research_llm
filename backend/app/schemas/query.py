from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2_000)
    document_id: str | None = None
    limit: int = Field(default=6, ge=1, le=20)


class Citation(BaseModel):
    document_id: str
    filename: str
    page: int
    score: float
    text: str


class QueryResponse(BaseModel):
    answer: str
    citations: list[Citation]
