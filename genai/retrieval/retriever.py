from uuid import UUID

from genai.embeddings.ollama import embed_texts
from genai.retrieval.models import RetrievedChunk, RetrievedKnowledge
from genai.vectorstore.knowledge import search_knowledge
from genai.vectorstore.qdrant import get_qdrant_client, search_chunks


def retrieve_sources(
    question: str,
    *,
    document_ids: list[UUID] | None,
    knowledge_ids: list[UUID],
    department: str | None = None,
    top_k: int = 5,
) -> list[RetrievedChunk]:

    question = question.strip()

    if not question:
        raise ValueError("Question cannot be empty")

    if top_k < 1:
        raise ValueError("top_k must be greater than zero")

    if document_ids == [] and not knowledge_ids:
        return []

    # Embedding the Question
    query_vector = embed_texts(
        [question],
        task="search_query"
    )[0]

    client = get_qdrant_client()

    sources: list[RetrievedChunk] = []

    try:
        # Qdrant search chunks
        if document_ids is None or document_ids:

            chunks = search_chunks(
                client,
                query_vector,
                limit=top_k,
                department=department,
                document_ids=document_ids,
            )

            for point in chunks:

                if point.payload is None:
                    raise ValueError("Retrieved point has no payload")

                sources.append(
                    	RetrievedChunk(
                        **point.payload,
                        point_id=str(point.id),
                        score=point.score,
                    )
                )

        # Search ticket knowledge with the same query vector
        if knowledge_ids:

            entries = search_knowledge(
                client,
                query_vector,
                limit=top_k,
                department=department,
                knowledge_ids=knowledge_ids,
            )

            for point in entries:

                if point.payload is None:
                    raise ValueError("Retrieved knowledge has no payload")

                sources.append(
                    RetrievedKnowledge(
                        **point.payload,
                        point_id=str(point.id),
                        score=point.score,
                    )
                )

    finally:
        client.close()

    sources.sort(key=lambda source: source.score, reverse=True)

    return sources[:top_k]

