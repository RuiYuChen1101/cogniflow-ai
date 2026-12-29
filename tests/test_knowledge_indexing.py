from unittest.mock import Mock
from uuid import uuid4

import pytest
from qdrant_client import QdrantClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.db.models import KnowledgeEntry, Ticket
from backend.services import knowledge_indexing
from genai.embeddings.knowledge import VECTOR_SIZE, KnowledgeVectors
from genai.vectorstore.knowledge import COLLECTION


@pytest.fixture
def db():
    engine = create_engine("sqlite://")

    Ticket.__table__.create(engine)
    KnowledgeEntry.__table__.create(engine)

    with Session(engine) as session:
        yield session

    engine.dispose()


@pytest.fixture
def client():
    client = QdrantClient(":memory:")

    try:
        yield client
    finally:
        client.close()


@pytest.fixture
def knowledge(db):

    ticket = Ticket(
        thread_id=uuid4(),
        question="How can I restore a VPN connection?",
        resolution="Restart the VPN client.",
        department="IT",
        status="closed",
        feedback_solved=True,
    )

    db.add(ticket)
    db.flush()

    entry = KnowledgeEntry(
        source_ticket_id=ticket.id,
        question=ticket.question,
        solution=ticket.resolution,
        department=ticket.department,
        status="pending",
    )

    db.add(entry)
    db.flush()

    return entry


@pytest.fixture
def mock_embed(monkeypatch):

    vectors = KnowledgeVectors(
        question=[1.0] + [0.0] * (VECTOR_SIZE - 1),
        solution=[0.0, 1.0] + [0.0] * (VECTOR_SIZE - 2),
    )

    mock = Mock(return_value=vectors)

    monkeypatch.setattr(
        knowledge_indexing,
        "embed_knowledge",
        mock,
    )

    return mock


def test_index_knowledge(db, client, knowledge, mock_embed):

    result = knowledge_indexing.index_knowledge(
        db, client, knowledge.id
    )

    assert result is True

    db.refresh(knowledge)

    assert knowledge.status == "indexed"

    points = client.retrieve(
        collection_name=COLLECTION,
        ids=[str(knowledge.id)],
        with_payload=True,
        with_vectors=True,
    )

    assert len(points) == 1
    assert points[0].payload["question"] == knowledge.question
    assert points[0].payload["solution"] == knowledge.solution
    assert set(points[0].vector) == {"question", "solution"}

    mock_embed.assert_called_once()


def test_skip_already_indexed(db, client, knowledge, mock_embed):

    knowledge.status = "indexed"
    db.flush()

    result = knowledge_indexing.index_knowledge(
        db, client, knowledge.id
    )

    assert result is True
    mock_embed.assert_not_called()


def test_embedding_failure(db, client, knowledge, mock_embed):

    mock_embed.side_effect = RuntimeError("Ollama unavailable")

    result = knowledge_indexing.index_knowledge(
        db, client, knowledge.id
    )

    db.refresh(knowledge)

    assert result is False
    assert knowledge.status == "failed"


def test_retry_failed_knowledge(db, client, knowledge, mock_embed):

    mock_embed.side_effect = RuntimeError("Ollama unavailable")

    first_result = knowledge_indexing.index_knowledge(
        db, client, knowledge.id
    )

    db.refresh(knowledge)

    assert first_result is False
    assert knowledge.status == "failed"

    # Restore the embedding service
    mock_embed.side_effect = None

    second_result = knowledge_indexing.index_knowledge(
        db, client, knowledge.id
    )

    db.refresh(knowledge)

    assert second_result is True
    assert knowledge.status == "indexed"
    assert mock_embed.call_count == 2

    assert client.count(
        collection_name=COLLECTION,
        exact=True,
    ).count == 1


def test_missing_knowledge(db, client, mock_embed):

    result = knowledge_indexing.index_knowledge(
        db, client, uuid4()
    )

    assert result is False

    mock_embed.assert_not_called()


def test_reuse_existing_vectors(db, client, knowledge, mock_embed):

    vectors = KnowledgeVectors(
        question=[1.0] + [0.0] * (VECTOR_SIZE - 1),
        solution=[0.0, 1.0] + [0.0] * (VECTOR_SIZE - 2),
    )

    result = knowledge_indexing.index_knowledge(
        db,
        client,
        knowledge.id,
        vectors=vectors,
    )

    assert result is True

    mock_embed.assert_not_called()

    db.refresh(knowledge)

    assert knowledge.status == "indexed"

    points = client.retrieve(
        collection_name=COLLECTION,
        ids=[str(knowledge.id)],
        with_vectors=True,
    )

    assert len(points) == 1
    assert points[0].vector["question"] == pytest.approx(vectors.question)
    assert points[0].vector["solution"] == pytest.approx(vectors.solution)
