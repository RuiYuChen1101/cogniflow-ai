from uuid import uuid4

import pytest
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams

from genai.embeddings.knowledge import VECTOR_SIZE, KnowledgeVectors
from genai.vectorstore.knowledge import (
    COLLECTION,
    ensure_knowledge_collection,
    search_knowledge,
    upsert_knowledge,
)


@pytest.fixture
def client():
    db = QdrantClient(":memory:")

    try:
        yield db
    finally:
        db.close()


def test_create_and_reuse(client):
    ensure_knowledge_collection(client)
    ensure_knowledge_collection(client)

    vectors = client.get_collection(COLLECTION).config.params.vectors

    assert set(vectors) == {"question", "solution"}

    assert all(
        v.size == 768 and v.distance == Distance.COSINE
        for v in vectors.values()
    )


@pytest.mark.parametrize(
    "size, distance",
    [
        (384, Distance.COSINE),
        (768, Distance.DOT),
    ],
)
def test_incompatible_vector(client, size, distance):
    client.create_collection(
        collection_name=COLLECTION,
        vectors_config={
            "question": VectorParams(
                size=768,
                distance=Distance.COSINE,
            ),
            "solution": VectorParams(
                size=size,
                distance=distance,
            ),
        },
    )

    with pytest.raises(ValueError, match="solution"):
        ensure_knowledge_collection(client)


def test_unnamed_vector(client):
    client.create_collection(
        collection_name=COLLECTION,
        vectors_config=VectorParams(
            size=768,
            distance=Distance.COSINE,
        ),
    )

    with pytest.raises(ValueError, match="question and solution"):
        ensure_knowledge_collection(client)


@pytest.fixture
def vectors():
    return KnowledgeVectors(
        question=[1.0] + [0.0] * (VECTOR_SIZE - 1),
        solution=[0.0, 1.0] + [0.0] * (VECTOR_SIZE - 2),
    )


def test_upsert_knowledge(client, vectors):

    ensure_knowledge_collection(client)

    knowledge_id = uuid4()
    ticket_id = uuid4()

    upsert_knowledge(
        client,
        knowledge_id=knowledge_id,
        source_ticket_id=ticket_id,
        question="How can I restore a VPN connection?",
        solution="Restart the VPN client.",
        department="IT",
        vectors=vectors,
    )

    points = client.retrieve(
        collection_name=COLLECTION,
        ids=[str(knowledge_id)],
        with_vectors=True,
        with_payload=True,
    )

    assert len(points) == 1

    point = points[0]

    assert str(point.id) == str(knowledge_id)
    assert point.payload["knowledge_id"] == str(knowledge_id)
    assert point.payload["source_ticket_id"] == str(ticket_id)
    assert point.payload["department"] == "IT"
    assert point.payload["question"] == "How can I restore a VPN connection?"
    assert point.payload["solution"] == "Restart the VPN client."

    assert set(point.vector) == {"question", "solution"}
    assert point.vector["question"] == pytest.approx(vectors.question)
    assert point.vector["solution"] == pytest.approx(vectors.solution)


def test_upsert_knowledge_is_idempotent(client, vectors):

    ensure_knowledge_collection(client)

    knowledge_id = uuid4()
    ticket_id = uuid4()

    for _ in range(2):
        upsert_knowledge(
            client,
            knowledge_id=knowledge_id,
            source_ticket_id=ticket_id,
            question="How can I restore a VPN connection?",
            solution="Restart the VPN client.",
            department="IT",
            vectors=vectors,
        )

    result = client.count(
        collection_name=COLLECTION,
        exact=True,
    )

    assert result.count == 1


def test_search_knowledge(client, vectors):

    ensure_knowledge_collection(client)

    it, hr, pending = uuid4(), uuid4(), uuid4()

    for key, dept in [(it, "IT"), (hr, "HR"), (pending, "IT")]:

        upsert_knowledge(
            client,
            knowledge_id=key,
            source_ticket_id=uuid4(),
            question="How can I restore a VPN connection?",
            solution="Restart the VPN client.",
            department=dept,
            vectors=vectors,
        )

    points = search_knowledge(
        client,
        vectors.question,
        knowledge_ids=[it, hr],
        department="IT",
    )

    assert len(points) == 1
    assert points[0].id == str(it)
    assert points[0].score == pytest.approx(1.0)
    assert points[0].payload["solution"] == "Restart the VPN client."
    assert points[0].vector is None


def test_search_without_indexed_ids(client, vectors):

    ensure_knowledge_collection(client)

    assert search_knowledge(
        client,
        vectors.question,
        knowledge_ids=[],
    ) == []


def test_search_missing_collection(client, vectors):

    assert search_knowledge(
        client,
        vectors.question,
        knowledge_ids=[uuid4()],
    ) == []