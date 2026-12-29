import os
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from backend.db.database import SessionLocal
from backend.db.models import KnowledgeEntry, Ticket
from backend.services.knowledge_persistence import save_knowledge
from genai.llm.schemas import KnowledgeExtraction


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_POSTGRES_TESTS") != "1",
    reason="PostgreSQL integration tests are disabled",
)


@pytest.fixture
def db():
    """Provide an isolated database transaction."""

    with SessionLocal() as session:
        try:
            yield session
        finally:
            session.rollback()


@pytest.fixture
def ticket(db):
    """Create an eligible ticket."""

    ticket = Ticket(
        thread_id=uuid4(),
        question="How can I restore a VPN connection?",
        resolution="Restart the VPN client and reconnect.",
        department="IT",
        status="closed",
        feedback_solved=True,
    )

    db.add(ticket)
    db.flush()

    return ticket


@pytest.fixture
def entry():
    """Provide a reusable knowledge entry."""

    return KnowledgeExtraction(
        reusable=True,
        question="How can I restore a VPN connection?",
        solution="Restart the VPN client and reconnect.",
    )


def test_save_knowledge(db, ticket, entry):

    knowledge_id = save_knowledge(db, ticket.id, entry)

    assert knowledge_id is not None

    knowledge = db.get(KnowledgeEntry, knowledge_id)

    assert knowledge is not None
    assert knowledge.source_ticket_id == ticket.id
    assert knowledge.question == entry.question
    assert knowledge.solution == entry.solution
    assert knowledge.department == ticket.department


def test_save_knowledge_is_idempotent(db, ticket, entry):

    first_id = save_knowledge(db, ticket.id, entry)
    second_id = save_knowledge(db, ticket.id, entry)

    assert first_id is not None
    assert first_id == second_id

    count = db.scalar(
        select(func.count())
        .select_from(KnowledgeEntry)
        .where(KnowledgeEntry.source_ticket_id == ticket.id)
    )

    assert count == 1


def test_initial_status_is_pending(db, ticket, entry):

    knowledge_id = save_knowledge(db, ticket.id, entry)

    knowledge = db.get(KnowledgeEntry, knowledge_id)

    assert knowledge is not None
    assert knowledge.status == "pending"


def test_reject_open_ticket(db, ticket, entry):

    ticket.status = "open"
    db.flush()

    result = save_knowledge(db, ticket.id, entry)

    assert result is None


def test_reject_non_reusable_knowledge(db, ticket):

    entry = KnowledgeExtraction(
        reusable=False,
        question="",
        solution="",
    )

    result = save_knowledge(db, ticket.id, entry)

    assert result is None


def test_reject_unsafe_knowledge(db, ticket):

    entry = KnowledgeExtraction(
        reusable=True,
        question="How can I contact support?",
        solution="Contact test@example.com for assistance.",
    )

    result = save_knowledge(db, ticket.id, entry)

    assert result is None


def test_reject_negative_feedback(db, ticket, entry):

    ticket.feedback_solved = False
    db.flush()

    result = save_knowledge(db, ticket.id, entry)

    assert result is None


def test_reject_missing_ticket(db, entry):

    result = save_knowledge(db, uuid4(), entry)

    assert result is None