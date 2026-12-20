from uuid import UUID

from qdrant_client.models import ScoredPoint

from genai.embeddings.ollama import embed_texts
from genai.retrieval.models import RetrievedChunk
from genai.vectorstore.qdrant import (
    get_qdrant_client,
    search_chunks,
)


def retrieve_chunks(
    question: str,
    department: str | None = None,
    top_k: int = 5,
    document_ids: list[UUID] | None = None
) -> list[ScoredPoint]:

    question = question.strip()

    if not question:
        raise ValueError("Question cannot be empty")

    if top_k < 1:
        raise ValueError("top_k must be greater than zero")
    
    if document_ids is not None and not document_ids:
        return []

    # Embedding the Question
    vectors = embed_texts(
        [question],
        task="search_query"
    )

    query_vector = vectors[0]

    client = get_qdrant_client()

    try:
        # Qdrant search chunks
        results = search_chunks(
            client,
            query_vector,
            limit=top_k,
            department=department,
            document_ids=document_ids
        )

        chunks = []

        for point in results:

            payload = point.payload

            if payload is None:
                raise ValueError("Retrieved point has no payload")

            chunk = RetrievedChunk(
                **payload,
                point_id=str(point.id),
                score=point.score
            )

            chunks.append(chunk)

        return chunks

    finally:
        client.close()