from uuid import UUID, uuid5

from langchain_core.documents import Document
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

from backend.config import settings


def get_qdrant_client() -> QdrantClient:

    return QdrantClient(url=settings.qdrant_url)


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