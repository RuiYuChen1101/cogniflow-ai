from uuid import UUID

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    HasIdCondition,
    MatchValue,
    PointStruct,
    ScoredPoint,
    VectorParams,
)

from genai.embeddings.knowledge import VECTOR_SIZE, KnowledgeVectors

COLLECTION = "ticket_knowledge"
VECTOR_NAMES = ("question", "solution")


def ensure_knowledge_collection(client: QdrantClient) -> None:
    """Create or validate the ticket knowledge collection."""

    if not client.collection_exists(COLLECTION):

        client.create_collection(
            collection_name=COLLECTION,
            vectors_config={
                name: VectorParams(
                    size=VECTOR_SIZE,
                    distance=Distance.COSINE,
                )
                for name in VECTOR_NAMES
            },
        )

    vectors = client.get_collection(COLLECTION).config.params.vectors

    if not isinstance(vectors, dict) or set(vectors) != set(VECTOR_NAMES):
        raise ValueError(
            f"{COLLECTION}: expected question and solution vectors"
        )

    for name, params in vectors.items():

        if params.size != VECTOR_SIZE or params.distance != Distance.COSINE:

            raise ValueError(
                f"{COLLECTION}.{name}: expected {VECTOR_SIZE} dimensions and Cosine"
            )


def upsert_knowledge(
    client: QdrantClient,
    *,
    knowledge_id: UUID,
    source_ticket_id: UUID,
    question: str,
    solution: str,
    department: str | None,
    vectors: KnowledgeVectors,
) -> None:
    """Insert or update a knowledge point in Qdrant."""

    point = PointStruct(
        id=str(knowledge_id),
        vector={
            "question": vectors.question,
            "solution": vectors.solution,
        },
        payload={
            "knowledge_id": str(knowledge_id),
            "source_ticket_id": str(source_ticket_id),
            "question": question,
            "solution": solution,
            "department": department,
        },
    )

    client.upsert(
        collection_name=COLLECTION,
        points=[point],
        wait=True,
    )

def search_knowledge(
    client: QdrantClient,
    query_vector: list[float],
    *,
    knowledge_ids: list[UUID],
    department: str | None = None,
    limit: int = 5,
) -> list[ScoredPoint]:

    if limit < 1:
        raise ValueError("limit must be positive")

    if not knowledge_ids or not client.collection_exists(COLLECTION):
        return []

    conditions = [
        HasIdCondition(has_id=[str(key) for key in knowledge_ids])
    ]

    if department is not None:
        conditions.append(
            FieldCondition(
                key="department",
                match=MatchValue(value=department.strip()),
            )
        )

    return client.query_points(
        collection_name=COLLECTION,
        query=query_vector,
        using="question",
        query_filter=Filter(must=conditions),
        limit=limit,
        with_payload=True,
        with_vectors=False,
    ).points