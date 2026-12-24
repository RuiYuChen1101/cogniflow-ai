from uuid import uuid4

import pytest
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

from backend.core.config import settings
from genai.vectorstore.qdrant import search_chunks


@pytest.fixture
def client():

    db = QdrantClient(":memory:")

    try:
        yield db

    finally:
        db.close()


def test_missing_collection(client):

    result = search_chunks(
        client,
        [1.0, 0.0]
    )

    assert result == []


def test_search_filters_and_limit(client):

    name = settings.qdrant_collection

    client.create_collection(
        name,
        vectors_config=VectorParams(
            size=2,
            distance=Distance.COSINE
        )
    )

    a = uuid4()
    b = uuid4()
    c = uuid4()

    rows = [
        (a, "IT", [0.6, 0.8]),
        (b, "IT", [0.8, 0.6]),
        (c, "HR", [1.0, 0.0])
    ]

    points = []

    for i, (doc, dept, vector) in enumerate(rows):

        point = PointStruct(
            id=i,
            vector=vector,
            payload={
                "department": dept,
                "document_id": str(doc)
            }
        )

        points.append(point)

    client.upsert(
        name,
        points=points
    )

    query = [1.0, 0.0]

    # Empty allowed documents
    assert search_chunks(
        client,
        query,
        document_ids=[]
    ) == []

    # Top 1
    results = search_chunks(
        client,
        query,
        limit=1
    )

    assert [p.id for p in results] == [2]

    # Department filter
    results = search_chunks(
        client,
        query,
        department="IT"
    )

    assert [p.id for p in results] == [1, 0]

    # Department and document filters
    results = search_chunks(
        client,
        query,
        department="IT",
        document_ids=[a, c]
    )

    assert [p.id for p in results] == [0]

    assert results[0].payload["document_id"] == str(a)

    assert results[0].vector is None