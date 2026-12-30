from datetime import UTC, datetime, timedelta
from unittest.mock import Mock
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.db.models import KnowledgeEntry, OutboxEvent, Ticket
from backend.workers import knowledge_worker as worker


@pytest.mark.parametrize("case, result", [
    ("notification", "idle"),
    ("indexed", "indexed"),
    ("skip", "skipped"),
    ("failed", "pending"),
    ("timeout", "pending"),
    ("last", "failed"),
    ("busy", "idle"),
])
def test_worker(monkeypatch, case, result):

    engine = create_engine("sqlite://")

    for model in (Ticket, OutboxEvent, KnowledgeEntry):
        model.__table__.create(engine)

    sessions = sessionmaker(engine)

    monkeypatch.setattr(worker, "SessionLocal", sessions)

    event_id = uuid4()
    ticket_id = uuid4()
    now = datetime.now(UTC)

    # Create temporary ticket and event
    with sessions.begin() as db:

        db.add(
            Ticket(
                id=ticket_id,
                thread_id=uuid4(),
                question="VPN",
            )
        )

        db.flush()

        db.add(
            OutboxEvent(
                id=event_id,
                ticket_id=ticket_id,
                payload={},
                event_type=(
                    "ticket.created"
                    if case == "notification"
                    else "knowledge.requested"
                ),
                status="processing" if case == "busy" else "pending",
                attempts=4 if case == "last" else 0,
                available_at=now + timedelta(
                    seconds=60 if case == "busy" else -1
                ),
            )
        )

    # Simulate the knowledge pipeline
    def process(db, client, source_id):

        assert not db.in_transaction()
        assert source_id == ticket_id

        if case in ("last", "timeout"):
            raise RuntimeError("Unavailable")

        if case == "skip":
            return None

        key = uuid4()

        with db.begin():

            db.add(
                KnowledgeEntry(
                    id=key,
                    source_ticket_id=source_id,
                    question="VPN",
                    solution="Reconnect",
                    status=case,
                )
            )

        return key

    pipeline = Mock(side_effect=process)

    monkeypatch.setattr(
        worker,
        "process_ticket_knowledge",
        pipeline,
    )

    # Execute one worker iteration
    assert worker.process_one(Mock()) == result

    assert pipeline.call_count == (
        0 if result == "idle" else 1
    )

    # Verify event status
    with sessions() as db:

        event = db.get(OutboxEvent, event_id)

        if result != "idle":

            assert event.status == (
                "sent" if result in ("indexed", "skipped") else result
            )

        if result == "pending":

            assert event.available_at.replace(tzinfo=UTC) > now

    engine.dispose()
    