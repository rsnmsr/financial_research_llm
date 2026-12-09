import re
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PyPdfError


class InvalidPdfError(ValueError):
    pass


def extract_pages(
    path: Path,
    page_start: int | None = None,
    page_end: int | None = None,
) -> list[dict[str, object]]:
    try:
        reader = PdfReader(path, strict=False)
    except PyPdfError as exc:
        raise InvalidPdfError(
            "The PDF is incomplete, corrupted, or not fully uploaded"
        ) from exc
    if reader.is_encrypted:
        raise InvalidPdfError("Encrypted PDFs are not supported")

    first_page = page_start or 1
    last_page = page_end or len(reader.pages)
    if first_page < 1 or last_page < first_page or last_page > len(reader.pages):
        raise InvalidPdfError(
            f"Page range must be between 1 and {len(reader.pages)}"
        )

    pages: list[dict[str, object]] = []
    for page_number in range(first_page, last_page + 1):
        page = reader.pages[page_number - 1]
        text = clean_text(page.extract_text() or "")
        if text:
            pages.append({"page": page_number, "text": text})

    if not pages:
        raise InvalidPdfError("No extractable text was found; scanned PDFs require OCR")
    return pages


def clean_text(text: str) -> str:
    text = text.replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"(?<=[a-z,])\n(?=[a-z])", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()
