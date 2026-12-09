from openai import OpenAI

from app.core.config import settings
from app.schemas.query import Citation


class OpenAIAnswerService:
    def __init__(self) -> None:
        self.client = OpenAI(
            api_key=settings.openai_api_key.get_secret_value(),
        )

    def answer(self, question: str, citations: list[Citation]) -> str:
        context = "\n\n".join(
            (
                f"[{index}] Document: {citation.filename}; "
                f"Page: {citation.page}\n{citation.text}"
            )
            for index, citation in enumerate(citations, start=1)
        )
        response = self.client.chat.completions.create(
            model=settings.openai_model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Answer financial research questions using only the supplied "
                        "context. Every factual claim must cite a relevant passage as "
                        "[n]. If the context does not contain the answer, say so "
                        "explicitly. Do not invent facts or citations."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"Question: {question}\n\n"
                        f"Retrieved context:\n{context}"
                    ),
                },
            ],
        )
        answer = response.choices[0].message.content
        if not answer:
            raise RuntimeError("The chat model returned an empty answer")
        return answer
