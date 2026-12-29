from unittest.mock import Mock, call
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from backend.db.models import KnowledgeEntry, Ticket
from backend.services import knowledge_pipeline
from genai.llm.schemas import KnowledgeExtraction


@pytest.fixture
def ticket():
    return Ticket(
        id=uuid4(),
        thread_id=uuid4(),
        question="My VPN is not working.",
        resolution="Restart the VPN client.",
        department="IT",
        status="closed",
        feedback_solved=True,
    )


@pytest.fixture
def db(ticket):
    session = Mock(spec=Session)
    saved = Mock(
        question='How can I restore a VPN connection?',
        solution='Restart the VPN client.',
    )

    session.get.side_effect = lambda model, key: (
        ticket if model is Ticket else saved
    )
    session.scalar.return_value = None
    return session


@pytest.fixture
def client():
    return Mock()


@pytest.fixture
def services(monkeypatch):

    mocks = Mock()

    mocks.extract_knowledge.return_value = KnowledgeExtraction(
        reusable=True,
        question="How can I restore a VPN connection?",
        solution="Restart the VPN client.",
    )

    mocks.embed_knowledge.return_value = Mock()
    mocks.ensure_knowledge_collection.return_value = None
    mocks.find_duplicate_candidate.return_value = None
    mocks.save_knowledge.return_value = uuid4()
    mocks.index_knowledge.return_value = True

    for name in (
        "extract_knowledge",
        "embed_knowledge",
        "ensure_knowledge_collection",
        "find_duplicate_candidate",
        "save_knowledge",
        "index_knowledge",
    ):
        monkeypatch.setattr(
            knowledge_pipeline,
            name,
            getattr(mocks, name),
        )

    return mocks


def test_process_ticket_knowledge(db, client, ticket, services):

    result = knowledge_pipeline.process_ticket_knowledge(
        db, client, ticket.id
    )

    entry = services.extract_knowledge.return_value
    vectors = services.embed_knowledge.return_value
    knowledge_id = services.save_knowledge.return_value

    assert result == knowledge_id

    assert services.mock_calls == [
        call.extract_knowledge(ticket),
        call.embed_knowledge(entry),
        call.ensure_knowledge_collection(client),
        call.find_duplicate_candidate(client, vectors),
        call.save_knowledge(db, ticket.id, entry),
        call.index_knowledge(db, client, knowledge_id, vectors=vectors),
    ]


def test_missing_ticket(db, client, services):

    db.get.side_effect = None
    db.get.return_value = None

    result = knowledge_pipeline.process_ticket_knowledge(
        db, client, uuid4()
    )

    assert result is None

    services.extract_knowledge.assert_not_called()
    services.save_knowledge.assert_not_called()
    services.index_knowledge.assert_not_called()


def test_rejected_knowledge(db, client, ticket, services):

    services.extract_knowledge.return_value = None

    result = knowledge_pipeline.process_ticket_knowledge(
        db, client, ticket.id
    )

    assert result is None

    services.embed_knowledge.assert_not_called()
    services.save_knowledge.assert_not_called()
    services.index_knowledge.assert_not_called()


def test_duplicate_knowledge(db, client, ticket, services):

    services.find_duplicate_candidate.return_value = Mock(
        point_id=str(uuid4())
    )

    result = knowledge_pipeline.process_ticket_knowledge(
        db, client, ticket.id
    )

    assert result is None

    services.save_knowledge.assert_not_called()
    services.index_knowledge.assert_not_called()


def test_persistence_rejected(db, client, ticket, services):

    services.save_knowledge.return_value = None

    result = knowledge_pipeline.process_ticket_knowledge(
        db, client, ticket.id
    )

    assert result is None

    services.index_knowledge.assert_not_called()


def test_already_indexed(db, client, ticket, services):

    existing = KnowledgeEntry(
        id=uuid4(),
        source_ticket_id=ticket.id,
        status="indexed",
    )

    db.scalar.return_value = existing

    result = knowledge_pipeline.process_ticket_knowledge(
        db, client, ticket.id
    )

    assert result == existing.id

    services.extract_knowledge.assert_not_called()
    services.embed_knowledge.assert_not_called()
    services.index_knowledge.assert_not_called()


def test_retry_failed_indexing(db, client, ticket, services):

    existing = KnowledgeEntry(
        id=uuid4(),
        source_ticket_id=ticket.id,
        status="failed",
    )

    db.scalar.return_value = existing

    result = knowledge_pipeline.process_ticket_knowledge(
        db, client, ticket.id
    )

    assert result == existing.id

    services.extract_knowledge.assert_not_called()
    services.save_knowledge.assert_not_called()

    services.index_knowledge.assert_called_once_with(
        db, client, existing.id
    )


def test_new_knowledge_indexing_failure(db, client, ticket, services):

    services.index_knowledge.return_value = False

    result = knowledge_pipeline.process_ticket_knowledge(
        db, client, ticket.id
    )

    assert result == services.save_knowledge.return_value

    services.save_knowledge.assert_called_once()
    services.index_knowledge.assert_called_once()

