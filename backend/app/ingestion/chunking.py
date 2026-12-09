from typing import TypedDict


class DocumentChunk(TypedDict):
    text: str
    page: int
    chunk_index: int


def chunk_pages(
    pages: list[dict[str, object]],
    chunk_size: int,
    overlap: int,
) -> list[DocumentChunk]:
    if chunk_size <= 0:
        raise ValueError("Chunk size must be positive")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("Chunk overlap must be between zero and chunk size")

    chunks: list[DocumentChunk] = []
    for page in pages:
        text = str(page["text"])
        page_number = int(page["page"])
        start = 0
        while start < len(text):
            end = min(start + chunk_size, len(text))
            if end < len(text):
                paragraph_break = text.rfind("\n\n", start, end)
                sentence_break = text.rfind(". ", start, end)
                preferred_break = max(paragraph_break, sentence_break)
                if preferred_break > start + chunk_size // 2:
                    end = preferred_break + 1

            chunk_text = text[start:end].strip()
            if chunk_text:
                chunks.append(
                    {
                        "text": chunk_text,
                        "page": page_number,
                        "chunk_index": len(chunks),
                    }
                )
            if end == len(text):
                break
            start = max(start + 1, end - overlap)

    return chunks
