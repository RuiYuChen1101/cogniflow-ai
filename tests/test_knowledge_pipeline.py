from unittest.mock import MagicMock, Mock, call
from uuid import uuid4

import pytest
from qdrant_client import QdrantClient
from sqlalchemy import create_engine, event, select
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
    session = MagicMock(spec=Session)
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
                call.find_duplicate_candidate(
            client,
            vectors,
            department=ticket.department,
        ),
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




@pytest.mark.parametrize("failure", ["none", "save", "status"])
def test_transaction_boundaries(ticket, monkeypatch, failure):

    from backend.services import knowledge_indexing
    from genai.embeddings.knowledge import VECTOR_SIZE, KnowledgeVectors
    from genai.vectorstore.knowledge import COLLECTION

    engine = create_engine("sqlite://")
    client = QdrantClient(":memory:")

    ticket_id = ticket.id

    vectors = KnowledgeVectors(
        question=[1.0] + [0.0] * (VECTOR_SIZE - 1),
        solution=[0.0, 1.0] + [0.0] * (VECTOR_SIZE - 2),
    )

    extract = Mock(
        return_value=KnowledgeExtraction(
            reusable=True,
            question=ticket.question,
            solution=ticket.resolution,
        )
    )

    embed = Mock(return_value=vectors)

    monkeypatch.setattr(
        knowledge_pipeline, "extract_knowledge", extract
    )

    monkeypatch.setattr(
        knowledge_pipeline, "embed_knowledge", embed
    )

    monkeypatch.setattr(
        knowledge_indexing, "embed_knowledge", embed
    )

    # Simulate transaction commit failures
    def fail_commit(session):

        if failure == "save" and session.info.get("saving"):
            raise RuntimeError("save commit failed")

        if failure == "status" and session.info.get("indexing"):
            raise RuntimeError("status commit failed")

    def save(*args):
        args[0].info["saving"] = True
        return real_save(*args)

    def index(*args, **kwargs):
        args[0].info["indexing"] = True
        return real_index(*args, **kwargs)

    real_save = knowledge_pipeline.save_knowledge
    real_index = knowledge_pipeline.index_knowledge

    monkeypatch.setattr(
        knowledge_pipeline, "save_knowledge", save
    )

    monkeypatch.setattr(
        knowledge_pipeline, "index_knowledge", index
    )

    try:
        # Create temporary database tables
        Ticket.__table__.create(engine)
        KnowledgeEntry.__table__.create(engine)

        with Session(engine) as session, session.begin():
            session.add(ticket)

        run = knowledge_pipeline.process_ticket_knowledge

        # Execute the pipeline
        with Session(engine) as session:

            event.listen(
                session,
                "before_commit",
                fail_commit,
            )

            if failure == "none":
                run(session, client, ticket_id)

            else:
                with pytest.raises(
                    RuntimeError,
                    match=f"{failure} commit failed",
                ):
                    run(session, client, ticket_id)

        # Verify persisted data
        with Session(engine) as check:

            row = check.scalar(select(KnowledgeEntry))

            if failure == "save":
                assert row is None
                assert client.count(COLLECTION).count == 0
                return

            expected_status = (
                "pending" if failure == "status" else "indexed"
            )

            assert row.status == expected_status

            knowledge_id = row.id

            assert client.count(COLLECTION).count == 1

        # Retry the pipeline
        with Session(engine) as retry:
            assert run(retry, client, ticket_id) == knowledge_id

        # Verify recovery and idempotency
        with Session(engine) as check:
            assert check.get(
                KnowledgeEntry, knowledge_id
            ).status == "indexed"

        assert client.count(COLLECTION).count == 1

        extract.assert_called_once()

        assert embed.call_count == (
            2 if failure == "status" else 1
        )

    finally:
        client.close()
        engine.dispose()
