from uuid import UUID, uuid5

from langchain_core.documents import Document
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    FilterSelector,
    MatchAny,
    MatchValue,
    PointStruct,
    Range,
    ScoredPoint,
    VectorParams,
)

from backend.core.config import settings


# Qdrant Client
def get_qdrant_client() -> QdrantClient:

    return QdrantClient(url=settings.qdrant_url)

# Create Client
def ensure_collection(client: QdrantClient) -> None:

    if not client.collection_exists(
        collection_name=settings.qdrant_collection
    ):

        client.create_collection(
            collection_name=settings.qdrant_collection,
            vectors_config=VectorParams(
                size=768,
                distance=Distance.COSINE
            )
        )

# Create Point and Upload to Qdrant
def upsert_chunks(
    client: QdrantClient,
    chunks: list[Document],
    vectors: list[list[float]],
    document_id: UUID,
    filename: str,
    department: str
) -> int:

    if len(chunks) != len(vectors):
        raise ValueError("Chunks and vectors must have the same length")

    points = []

    for chunk, vector in zip(chunks, vectors, strict=True):

        chunk_index = chunk.metadata["chunk_index"]

        point_id = str(uuid5(document_id, str(chunk_index)))

        point = PointStruct(
            id=point_id,
            vector=vector,
            payload={
                "document_id": str(document_id),
                "filename": filename,
                "department": department,
                "page": chunk.metadata.get("page"),
                "section": chunk.metadata.get("section"),
                "chunk_index": chunk_index,
                "start_index": chunk.metadata["start_index"],
                "text": chunk.page_content
            }
        )

        points.append(point)

    if not points:
        return 0

    client.upsert(
        collection_name=settings.qdrant_collection,
        points=points,
        wait=True
    )

    return len(points)

# Delete Document
def delete_document_points(client: QdrantClient, document_id: UUID) -> None:

    document_filter = Filter(
        must=[
            FieldCondition(
                key="document_id",
                match=MatchValue(
                    value=str(document_id)
                )
            )
        ]
    )

    client.delete(
        collection_name=settings.qdrant_collection,
        points_selector=FilterSelector(
            filter=document_filter
        ),
        wait=True
    )

# Delete Document Remain Points 
def delete_stale_document_points(
    client: QdrantClient,
    document_id: UUID,
    chunk_count: int
) -> None:

    client.delete(
        collection_name=settings.qdrant_collection,
        points_selector=FilterSelector(
            filter=Filter(
                must=[
                    FieldCondition(
                        key="document_id",
                        match=MatchValue(
                            value=str(document_id)
                        )
                    ),
                    FieldCondition(
                        key="chunk_index",
                        range=Range(gte=chunk_count)
                    )
                ]
            )
        ),
        wait=True
    )

# Search chunks
def search_chunks(
    client: QdrantClient,
    query_vector: list[float],
    limit: int = 5,
    department: str | None = None,
    document_ids: list[UUID] | None = None
) -> list[ScoredPoint]:

    if document_ids is not None and not document_ids:
        return []

    if not client.collection_exists(
        settings.qdrant_collection
    ):
        return []

    conditions = []

    if department is not None:
        conditions.append(
            FieldCondition(
                key="department",
                match=MatchValue(value=department)
            )
        )

    if document_ids is not None:
        conditions.append(
            FieldCondition(
                key="document_id",
                match=MatchAny(
                    any=[str(doc_id) for doc_id in document_ids]
                )
            )
        )

    query_filter = (
        Filter(must=conditions)
        if conditions
        else None
    )

    results = client.query_points(
        collection_name=settings.qdrant_collection,
        query=query_vector,
        query_filter=query_filter,
        limit=limit,
        with_payload=True,
        with_vectors=False
    )

    return results.points