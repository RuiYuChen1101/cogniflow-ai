from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.db.database import get_db
from backend.db.models import OutboxEvent, Ticket
from backend.main import app
from backend.services import ticket_service

URL = "/api/tickets"


# Temporary database
@pytest.fixture
def sessions(monkeypatch):

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Ticket.__table__.create(engine)
    OutboxEvent.__table__.create(engine)

    factory = sessionmaker(
        bind=engine,
        expire_on_commit=False
    )

    monkeypatch.setattr(
        ticket_service,
        "SessionLocal",
        factory
    )

    try:
        yield factory

    finally:
        engine.dispose()


# FastAPI test client
@pytest.fixture
def client(sessions, monkeypatch):

    def test_db():
        with sessions() as db:
            yield db

    monkeypatch.setitem(
        app.dependency_overrides,
        get_db,
        test_db
    )

    with TestClient(app) as c:
        yield c


# Create an open ticket
@pytest.fixture
def path(sessions):

    ticket_id = ticket_service.create_ticket(
        uuid4(),
        "Vacation days?"
    )

    return f"{URL}/{ticket_id}"


# Ticket creation and idempotency
def test_create_ticket(sessions):

    thread = uuid4()

    first = ticket_service.create_ticket(
        thread,
        "VPN?"
    )

    assert ticket_service.create_ticket(
        thread,
        "VPN?"
    ) == first

    assert ticket_service.create_ticket(
        uuid4(),
        "VPN?"
    ) != first

    with sessions() as db:

        rows = db.scalars(
            select(Ticket).where(
                Ticket.thread_id == thread
            )
        ).all()

        assert len(rows) == 1
        assert rows[0].id == first
        assert rows[0].question == "VPN?"
        assert rows[0].status == "open"
        assert rows[0].resolution is None


# List, filtering and pagination
def test_list(client, sessions):

    with sessions.begin() as db:

        for day, dept in [(1, "IT"), (2, "HR")]:

            db.add(
                Ticket(
                    thread_id=uuid4(),
                    question="Help",
                    department=dept,
                    created_at=datetime(
                        2026, 1, day, tzinfo=UTC
                    ),
                )
            )

    rows = client.get(URL).json()

    assert [
        r["department"] for r in rows
    ] == ["HR", "IT"]

    assert client.get(
        URL + "?limit=1&offset=1"
    ).json() == rows[1:]

    assert client.get(
        URL + "?status=open&department=IT"
    ).json() == rows[1:]

    assert client.get(
        URL + "?status=closed"
    ).json() == []


# Complete ticket lifecycle
def test_lifecycle(client, path):

    assert client.get(
        path
    ).json()["status"] == "open"

    assert client.post(
        path + "/start"
    ).json()["status"] == "in_progress"

    response = client.post(
        path + "/resolve",
        json={
            "resolution": "  HR replied  "
        }
    )

    assert response.status_code == 200
    assert response.json()["status"] == "resolved"
    assert response.json()["resolution"] == "HR replied"

    closed = client.post(
        path + "/close"
    )

    assert closed.status_code == 200

    assert closed.json() == {
        **response.json(),
        "status": "closed"
    }

    assert client.get(path).json() == closed.json()

    assert client.get(
        URL + "?status=closed"
    ).json() == [closed.json()]


# Invalid state transitions
@pytest.mark.parametrize(
    "stage",
    [
        "open",
        "in_progress",
        "resolved",
        "closed",
    ],
)
def test_conflicts(client, path, stage):

    actions = {
        "start": None,
        "resolve": {"resolution": "Original"},
        "close": None,
    }

    allowed = {
        "open": "start",
        "in_progress": "resolve",
        "resolved": "close",
    }

    steps = [
        "open",
        "in_progress",
        "resolved",
        "closed"
    ].index(stage)

    for action in list(actions)[:steps]:

        assert client.post(
            f"{path}/{action}",
            json=actions[action]
        ).status_code == 200

    before = client.get(path).json()

    assert before["status"] == stage

    for action in actions:

        if action != allowed.get(stage):

            body = (
                {"resolution": "Overwrite"}
                if action == "resolve"
                else None
            )

            assert client.post(
                f"{path}/{action}",
                json=body
            ).status_code == 409

    assert client.get(path).json() == before


# Invalid resolution payload
@pytest.mark.parametrize(
    "body",
    [
        {},
        {"resolution": "   "},
        {"resolution": "x" * 5001},
        {"resolution": "OK", "status": "closed"},
    ],
)
def test_bad_resolution(client, path, body):

    assert client.post(
        path + "/start"
    ).status_code == 200

    assert client.post(
        path + "/resolve",
        json=body
    ).status_code == 422

    assert client.get(
        path
    ).json()["status"] == "in_progress"


# Invalid query parameters
@pytest.mark.parametrize(
    "query",
    [
        "limit=0",
        "limit=101",
        "offset=-1",
        "status=bad",
    ],
)
def test_bad_query(client, query):

    response = client.get(
        f"{URL}?{query}"
    )

    assert response.status_code == 422


# Invalid or nonexistent ticket ID
@pytest.mark.parametrize(
    "ticket_id, code",
    [
        (uuid4(), 404),
        ("invalid", 422),
    ],
)

def test_bad_id(client, ticket_id, code):

    url = f"{URL}/{ticket_id}"

    assert client.get(
        url
    ).status_code == code

    assert client.post(
        url + "/start"
    ).status_code == code

    assert client.post(
        url + "/resolve",
        json={"resolution": "OK"}
    ).status_code == code

    assert client.post(
        url + "/close"
    ).status_code == code

def test_ticket_created_event(sessions):

    thread_id = uuid4()

    ticket_id = ticket_service.create_ticket(
        thread_id,
        "VPN?",
    )

    duplicate_id = ticket_service.create_ticket(
        thread_id,
        "VPN?",
    )

    assert ticket_id == duplicate_id

    with sessions() as db:

        event = db.scalars(
            select(OutboxEvent)
        ).one()

        assert event.ticket_id == ticket_id
        assert event.event_type == "ticket.created"
        assert event.status == "pending"
        assert event.attempts == 0

        assert event.payload == {
            "ticket_id": str(ticket_id),
            "question": "VPN?",
            "department": None,
            "status": "open",
        }


def test_ticket_resolved_event(sessions):

    ticket_id = ticket_service.create_ticket(
        thread_id=uuid4(),
        question="VPN?",
        requester_email="employee@cogniflow.example",
    )

    with sessions() as db:

        ticket_service.start_ticket(db, ticket_id)

        ticket_service.resolve_ticket(
            db,
            ticket_id,
            resolution="Please reconnect to the VPN.",
        )

    with sessions() as db:

        event = db.scalars(
            select(OutboxEvent).where(
                OutboxEvent.ticket_id == ticket_id,
                OutboxEvent.event_type == "ticket.resolved",
            )
        ).one()

        assert event.status == "pending"
        assert event.attempts == 0

        assert event.payload == {
            "ticket_id": str(ticket_id),
            "requester_email": "employee@cogniflow.example",
            "question": "VPN?",
            "resolution": "Please reconnect to the VPN.",
            "status": "resolved",
        }


def test_resolve_ticket_without_email(sessions):

    ticket_id = ticket_service.create_ticket(
        thread_id=uuid4(),
        question="VPN?",
    )

    with sessions() as db:

        ticket_service.start_ticket(db, ticket_id)

        ticket = ticket_service.resolve_ticket(
            db,
            ticket_id,
            resolution="Please reconnect to the VPN.",
        )

        assert ticket.status == "resolved"

    with sessions() as db:

        events = db.scalars(
            select(OutboxEvent).where(
                OutboxEvent.ticket_id == ticket_id,
                OutboxEvent.event_type == "ticket.resolved",
            )
        ).all()

        assert len(events) == 0


def test_resolve_ticket_twice(sessions):

    ticket_id = ticket_service.create_ticket(
        thread_id=uuid4(),
        question="VPN?",
        requester_email="employee@cogniflow.example",
    )

    with sessions() as db:

        ticket_service.start_ticket(db, ticket_id)

        ticket_service.resolve_ticket(
            db,
            ticket_id,
            resolution="Please reconnect to the VPN.",
        )

        with pytest.raises(ticket_service.TicketStatusConflict):

            ticket_service.resolve_ticket(
                db,
                ticket_id,
                resolution="Another resolution.",
            )

    with sessions() as db:

        events = db.scalars(
            select(OutboxEvent).where(
                OutboxEvent.ticket_id == ticket_id,
                OutboxEvent.event_type == "ticket.resolved",
            )
        ).all()

        assert len(events) == 1
        assert events[0].payload["resolution"] == (
            "Please reconnect to the VPN."
        )


@pytest.mark.parametrize("solved", [True, False])
def test_ticket_feedback(client, path, solved):

    # Start ticket
    client.post(path + "/start")

    # Resolve ticket
    client.post(
        path + "/resolve",
        json={"resolution": "Problem fixed."},
    )

    # Submit feedback
    response = client.post(
        path + "/feedback",
        json={"solved": solved},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "closed"
    assert data["feedback_solved"] is solved
    assert data["feedback_at"] is not None

    # Verify persistence
    response = client.get(path)

    assert response.status_code == 200
    assert response.json()["feedback_solved"] is solved
    assert response.json()["status"] == "closed"

def test_duplicate_feedback(client, path):

    client.post(path + "/start")

    client.post(
        path + "/resolve",
        json={"resolution": "Problem fixed."},
    )

    first = client.post(
        path + "/feedback",
        json={"solved": False},
    )

    assert first.status_code == 200

    second = client.post(
        path + "/feedback",
        json={"solved": True},
    )

    assert second.status_code == 409

    assert second.json()["detail"] == (
        "Feedback has already been submitted"
    )

    # Preserve original feedback
    response = client.get(path)

    assert response.json()["feedback_solved"] is False


@pytest.mark.parametrize(
    "status",
    ["open", "in_progress", "closed"],
)
def test_feedback_invalid_status(client, path, status):

    if status in ("in_progress", "closed"):
        client.post(path + "/start")

    if status == "closed":

        client.post(
            path + "/resolve",
            json={"resolution": "Problem fixed."},
        )

        client.post(path + "/close")

    response = client.post(
        path + "/feedback",
        json={"solved": True},
    )

    assert response.status_code == 409

    assert response.json()["detail"] == (
        "Only resolved tickets can receive feedback"
    )

def test_feedback_unknown_ticket(client):

    response = client.post(
        f"{URL}/{uuid4()}/feedback",
        json={"solved": True},
    )

    assert response.status_code == 404

@pytest.mark.parametrize(
    "body",
    [
        {},
        {"solved": None},
        {"solved": "true"},
        {"solved": "false"},
        {"solved": 1},
        {"solved": 0},
        {"solved": True, "extra": "invalid"},
    ],
)
def test_feedback_invalid_request(client, path, body):

    response = client.post(
        path + "/feedback",
        json=body,
    )

    assert response.status_code == 422