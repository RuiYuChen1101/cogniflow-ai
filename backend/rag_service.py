from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.retrieval_service import retrieve_indexed_chunks
from genai.llm.base import LLMProvider
from genai.prompts.rag import build_rag_prompt
from genai.prompts.templates import RAG_SYSTEM_PROMPT
from genai.retrieval.models import RetrievedChunk


class RAGResult(BaseModel):

    answer: str
    sources: list[RetrievedChunk]


def generate_rag_answer(
    db: Session,
    provider: LLMProvider,
    question: str,
    department: str | None = None,
    top_k: int = 3
) -> RAGResult:

    # Get Answer Context
    chunks = retrieve_indexed_chunks(
        db=db,
        question=question,
        department=department,
        top_k=top_k
    )

    if not chunks:
        return RAGResult(
            answer="No relevant documents were found.",
            sources=[]
        )

    # Build Prompt with Question and Context
    prompt = build_rag_prompt(
        question=question,
        chunks=chunks
    )

    answer = provider.generate(
        prompt=prompt,
        system_prompt=RAG_SYSTEM_PROMPT
    )

    return RAGResult(
        answer=answer,
        sources=chunks
    )