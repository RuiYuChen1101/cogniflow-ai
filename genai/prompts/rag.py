from langchain_core.prompts import PromptTemplate

from genai.prompts.templates import RAG_PROMPT_TEMPLATE
from genai.retrieval.models import RetrievedKnowledge, RetrievedSource


# Expand Searched Context Information
def build_context(chunks: list[RetrievedSource]) -> str:

    sources = []

    for index, chunk in enumerate(chunks, start=1):

        if isinstance(chunk, RetrievedKnowledge):

            sources.append(
                f"[{index}]\n"
                f"Department: {chunk.department or 'N/A'}\n"
                f"Ticket question: {chunk.question}\n"
                f"Solution: {chunk.solution}"
            )

            continue

        page = chunk.page + 1 if chunk.page is not None else "N/A"

        source = (
            f"[{index}]\n"
            f"Document: {chunk.filename}\n"
            f"Department: {chunk.department}\n"
            f"Page: {page}\n"
            f"Section: {chunk.section or 'N/A'}\n"
            f"Content: {chunk.text}"
        )

        sources.append(source)

    return "\n\n".join(sources)


# Build User Prompt with Context and Question
def build_rag_prompt(
    question: str,
    chunks: list[RetrievedSource]
) -> str:

    context = build_context(chunks)

    template = PromptTemplate.from_template(
        RAG_PROMPT_TEMPLATE
    )

    return template.format(
        context=context,
        question=question
    )