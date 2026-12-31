from datetime import UTC, datetime, timedelta
from unittest.mock import Mock
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from backend.core.feedback_token import hash_feedback_token
from backend.db.models import OutboxEvent, Ticket
from backend.services import ticket_service
from backend.services.ticket_permissions import ServiceActor
from backend.workers import notification_worker as worker


@pytest.fixture
def sessions(monkeypatch, feedback_key):

    engine = create_engine("sqlite://")

    Ticket.__table__.create(engine)
    OutboxEvent.__table__.create(engine)

    factory = sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )

    monkeypatch.setattr(
        ticket_service,
        "SessionLocal",
        factory,
    )

    monkeypatch.setattr(
        worker,
        "SessionLocal",
        factory,
    )

    try:
        yield factory
    finally:
        engine.dispose()


@pytest.fixture
def send(monkeypatch):

    mock = Mock()

    monkeypatch.setattr(
        worker,
        "notify_ticket_created",
        mock,
    )

    return mock


@pytest.fixture
def send_resolved(monkeypatch):

    mock = Mock()

    monkeypatch.setattr(
        worker,
        "notify_ticket_resolved",
        mock,
    )

    return mock


@pytest.fixture
def clock(monkeypatch):

    mock = Mock()

    mock.now.return_value = (
        datetime.now(UTC) + timedelta(days=1)
    )

    monkeypatch.setattr(
        worker,
        "datetime",
        mock,
    )

    return mock


def read_event(sessions):

    with sessions() as db:

        return db.scalars(
            select(OutboxEvent)
        ).one()


def test_idle(sessions, send):

    assert worker.process_one() == "idle"

    send.assert_not_called()


def test_success(sessions, send, clock):

    ticket_id = ticket_service.create_ticket(
        uuid4(),
        "VPN?",
    )

    assert worker.process_one() == "sent"

    assert worker.process_one() == "idle"

    send.assert_called_once_with(
        ticket_id=str(ticket_id),
        question="VPN?",
        department=None,
    )

    event = read_event(sessions)

    assert event.status == "sent"
    assert event.attempts == 1
    assert event.sent_at is not None
    assert event.last_error is None


def test_recovery(sessions, send, clock):

    ticket_service.create_ticket(
        uuid4(),
        "VPN?",
    )

    send.side_effect = [
        httpx.ConnectError("offline"),
        None,
    ]

    assert worker.process_one() == "pending"

    event = read_event(sessions)

    assert event.last_error == "ConnectError"
    assert event.sent_at is None

    clock.now.return_value += timedelta(seconds=4)

    assert worker.process_one() == "idle"

    clock.now.return_value += timedelta(seconds=1)

    assert worker.process_one() == "sent"

    event = read_event(sessions)

    assert event.attempts == 2
    assert event.last_error is None
    assert send.call_count == 2


def test_retry_limit(sessions, send, clock):

    ticket_service.create_ticket(
        uuid4(),
        "VPN?",
    )

    send.side_effect = httpx.ConnectError("offline")

    for delay in (5, 10, 20, 40):

        assert worker.process_one() == "pending"

        clock.now.return_value += timedelta(
            seconds=delay - 1
        )

        assert worker.process_one() == "idle"

        clock.now.return_value += timedelta(
            seconds=1
        )

    assert worker.process_one() == "failed"

    clock.now.return_value += timedelta(days=1)

    assert worker.process_one() == "idle"

    assert send.call_count == 5

    event = read_event(sessions)

    assert event.status == "failed"
    assert event.attempts == 5


def test_expired_lease(sessions, send, clock):

    ticket_service.create_ticket(
        uuid4(),
        "VPN?",
    )

    with sessions.begin() as db:

        event = db.scalars(
            select(OutboxEvent)
        ).one()

        event.status = "processing"
        event.attempts = 1

        event.available_at = (
            clock.now.return_value
            + timedelta(seconds=60)
        )

    assert worker.process_one() == "idle"

    send.assert_not_called()

    clock.now.return_value += timedelta(seconds=60)

    assert worker.process_one() == "sent"

    assert read_event(sessions).attempts == 2

    send.assert_called_once()


def test_resolved_notification_success(
    sessions, send, send_resolved, clock
):

    ticket_id = ticket_service.create_ticket(
        thread_id=uuid4(),
        question="VPN?",
        requester_email="employee@cogniflow.example",
    )

    # Process ticket.created
    assert worker.process_one() == "sent"

    send.assert_called_once()

    with sessions() as db:

        ticket_service.start_ticket(db, ticket_id, actor=ServiceActor.N8N)

        ticket_service.resolve_ticket(
            db,
            ticket_id,
            resolution="Please reconnect to the VPN.",
            actor=ServiceActor.N8N,
        )

    # Process ticket.resolved
    assert worker.process_one() == "sent"

    assert worker.process_one() == "idle"

    # Retrieve the decrypted token
    feedback_token = send_resolved.call_args.kwargs[
        "feedback_token"
    ]

    assert isinstance(feedback_token, str)
    assert feedback_token

    # Verify token against the stored hash
    with sessions() as db:

        ticket = db.get(Ticket, ticket_id)

        assert ticket is not None

        assert (
            hash_feedback_token(feedback_token)
            == ticket.feedback_token_hash
        )

    # Verify notification arguments
    send_resolved.assert_called_once_with(
        ticket_id=str(ticket_id),
        requester_email="employee@cogniflow.example",
        question="VPN?",
        resolution="Please reconnect to the VPN.",
        feedback_token=feedback_token,
    )

    send.assert_called_once()


def test_resolved_notification_retry(
    sessions, send, send_resolved, clock
):

    ticket_id = ticket_service.create_ticket(
        thread_id=uuid4(),
        question="VPN?",
        requester_email="employee@cogniflow.example",
    )

    assert worker.process_one() == "sent"

    with sessions() as db:

        ticket_service.start_ticket(db, ticket_id, actor=ServiceActor.N8N)

        ticket_service.resolve_ticket(
            db,
            ticket_id,
            resolution="Please reconnect to the VPN.",
            actor=ServiceActor.N8N,
        )

    # Simulate a network failure followed by success
    send_resolved.side_effect = [
        httpx.ConnectError("offline"),
        None,
    ]

    assert worker.process_one() == "pending"

    # Retry delay has not expired
    assert worker.process_one() == "idle"

    # Advance simulated time
    clock.now.return_value += timedelta(seconds=6)

    assert worker.process_one() == "sent"
    first_token = send_resolved.call_args_list[0].kwargs[
        "feedback_token"
    ]

    second_token = send_resolved.call_args_list[1].kwargs[
        "feedback_token"
    ]

    assert first_token is not None
    assert first_token == second_token
    assert send_resolved.call_count == 2

    send.assert_called_once()