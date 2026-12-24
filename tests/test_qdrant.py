from uuid import UUID, uuid5

import pytest
from langchain_core.documents import Document
from qdrant_client import QdrantClient
from qdrant_client.models import Distance

from backend.core.config import settings
from genai.vectorstore.qdrant import ensure_collection, upsert_chunks

DOCUMENT_ID = UUID("00000000-0000-0000-0000-000000000001")


@pytest.fixture
def client():

    qdrant = QdrantClient(":memory:")

    try:
        yield qdrant
    finally:
        qdrant.close()


@pytest.fixture
def sample_data():

    chunks = [
        Document(
            page_content="Install the VPN client.",
            metadata={
                "page": 0,
                "section": "1. Installation",
                "chunk_index": 0,
                "start_index": 0
            }
        ),
        Document(
            page_content="Enter the server address.",
            metadata={
                "page": 0,
                "section": "2. Configuration",
                "chunk_index": 1,
                "start_index": 24
            }
        )
    ]

    vectors = [
        [1.0] + [0.0] * 767,
        [0.0, 1.0] + [0.0] * 766
    ]

    return chunks, vectors


def test_ensure_collection(client):

    ensure_collection(client)

    assert client.collection_exists(settings.qdrant_collection)

    collection = client.get_collection(
        settings.qdrant_collection
    )

    assert collection.config.params.vectors.size == 768
    assert collection.config.params.vectors.distance == Distance.COSINE

    ensure_collection(client)

    assert len(client.get_collections().collections) == 1


def test_upsert_chunks(client, sample_data):

    chunks, vectors = sample_data

    ensure_collection(client)

    count = upsert_chunks(
        client,
        chunks,
        vectors,
        DOCUMENT_ID,
        "vpn_guide.pdf",
        "IT"
    )

    assert count == 2

    assert client.count(settings.qdrant_collection).count == 2

    point_id = str(uuid5(DOCUMENT_ID, "0"))

    points = client.retrieve(
        collection_name=settings.qdrant_collection,
        ids=[point_id],
        with_payload=True,
        with_vectors=True
    )

    assert len(points) == 1

    point = points[0]

    assert point.id == point_id
    assert point.vector == pytest.approx(vectors[0])

    assert point.payload == {
        "document_id": str(DOCUMENT_ID),
        "filename": "vpn_guide.pdf",
        "department": "IT",
        "page": 0,
        "section": "1. Installation",
        "chunk_index": 0,
        "start_index": 0,
        "text": "Install the VPN client."
    }


def test_upsert_is_idempotent(client, sample_data):

    chunks, vectors = sample_data

    ensure_collection(client)

    upsert_chunks(
        client,
        chunks,
        vectors,
        DOCUMENT_ID,
        "vpn_guide.pdf",
        "IT"
    )

    chunks[0].page_content = "Install the latest VPN client."

    upsert_chunks(
        client,
        chunks,
        vectors,
        DOCUMENT_ID,
        "vpn_guide.pdf",
        "IT"
    )

    assert client.count(settings.qdrant_collection).count == 2

    points = client.retrieve(
        collection_name=settings.qdrant_collection,
        ids=[str(uuid5(DOCUMENT_ID, "0"))]
    )

    assert points[0].payload["text"] == (
        "Install the latest VPN client."
    )


def test_mismatched_vectors(client, sample_data):

    chunks, vectors = sample_data

    ensure_collection(client)

    with pytest.raises(ValueError):

        upsert_chunks(
            client,
            chunks,
            vectors[:1],
            DOCUMENT_ID,
            "vpn_guide.pdf",
            "IT"
        )

    assert client.count(settings.qdrant_collection).count == 0


def test_empty_chunks(client):

    ensure_collection(client)

    count = upsert_chunks(
        client,
        [],
        [],
        DOCUMENT_ID,
        "vpn_guide.pdf",
        "IT"
    )

    assert count == 0
    assert client.count(settings.qdrant_collection).count == 0