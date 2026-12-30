from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.services.retrieval_service import retrieve_indexed_sources
from genai.llm.base import LLMProvider
from genai.llm.schemas import RAGGeneration
from genai.prompts.rag import build_rag_prompt
from genai.prompts.templates import RAG_SYSTEM_PROMPT
from genai.retrieval.models import RetrievedSource


class RAGResult(BaseModel):

    answer: str
    answerable: bool
    sources: list[RetrievedSource]


def validate_citations(
    generation: RAGGeneration,
    chunks: list[RetrievedSource]
) -> list[RetrievedSource]:

    if not generation.answerable:

        if generation.citations:
            raise ValueError(
                "Unanswerable response cannot contain citations"
            )

        return []

    if not generation.citations:
        raise ValueError(
            "Answerable response requires citations"
        )

    sources = []
    seen = set()

    for citation in generation.citations:

        if citation < 1 or citation > len(chunks):
            raise ValueError(
                f"Invalid citation number: {citation}"
            )

        if citation in seen:
            continue

        seen.add(citation)

        sources.append(chunks[citation - 1])

    return sources



def generate_rag_answer(
    db: Session,
    provider: LLMProvider,
    question: str,
    department: str | None = None,
    top_k: int = 3
) -> RAGResult:

    # Get Answer Context
    chunks = retrieve_indexed_sources(
        db=db,
        question=question,
        department=department,
        top_k=top_k
    )

    if not chunks:
        return RAGResult(
            answer="No relevant documents were found.",
            answerable=False,
            sources=[]
        )

    # Build Prompt with Question and Context
    prompt = build_rag_prompt(
        question=question,
        chunks=chunks
    )

    response = provider.generate(
        prompt=prompt,
        system_prompt=RAG_SYSTEM_PROMPT,
        response_format= RAGGeneration.model_json_schema()
    )

    # Validate JSON
    generation = RAGGeneration.model_validate_json(
        response,
        strict=True
    )

    sources = validate_citations(
        generation=generation,
        chunks=chunks
    )

    # Prevent Unsupported Answer
    if not generation.answerable:

        return RAGResult(
            answer=(
                "I could not find sufficient information "
                "in the knowledge base to answer this question."
            ),
            answerable=False,
            sources=[],
        )

    return RAGResult(
        answer=generation.answer,
        answerable=True,
        sources=sources,
    )
