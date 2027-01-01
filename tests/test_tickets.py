from datetime import UTC, datetime, timedelta
from secrets import token_hex
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.api.auth import get_current_employee
from backend.api.tickets import get_ticket_actor
from backend.core.config import settings
from backend.core.feedback_token import (
    decrypt_feedback_token,
    hash_feedback_token,
)
from backend.db.database import get_db
from backend.db.models import Department, Employee, OutboxEvent, Ticket
from backend.main import app
from backend.services import ticket_service
from backend.services.ticket_permissions import ServiceActor

URL = "/api/tickets"


# Temporary database
@pytest.fixture
def sessions(monkeypatch, feedback_key):

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Department.__table__.create(engine)
    Employee.__table__.create(engine)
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


@pytest.fixture
def as_admin(monkeypatch):

    admin = Employee(
        id=uuid4(),
        role="admin",
        is_active=True,
    )

    for dependency in (
        get_current_employee,
        get_ticket_actor,
    ):

        monkeypatch.setitem(
            app.dependency_overrides,
            dependency,
            lambda: admin,
        )

# List, filtering and pagination
@pytest.mark.usefixtures("as_admin")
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


@pytest.mark.usefixtures("as_admin")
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
@pytest.mark.usefixtures("as_admin")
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
@pytest.mark.usefixtures("as_admin")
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
@pytest.mark.usefixtures("as_admin")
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
@pytest.mark.usefixtures("as_admin")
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

        ticket_service.start_ticket(db, ticket_id, actor=ServiceActor.N8N)

        ticket_service.resolve_ticket(
            db,
            ticket_id,
            resolution="Please reconnect to the VPN.",
            actor=ServiceActor.N8N,
        )

    with sessions() as db:

        ticket = db.get(Ticket, ticket_id)

        assert ticket is not None
        assert ticket.status == "resolved"

        # Verify feedback token information
        assert ticket.feedback_token_hash is not None
        assert len(ticket.feedback_token_hash) == 64
        assert ticket.feedback_token_expires_at is not None

        # Retrieve the resolution event
        event = db.scalars(
            select(OutboxEvent).where(
                OutboxEvent.ticket_id == ticket_id,
                OutboxEvent.event_type == "ticket.resolved",
            )
        ).one()

        assert event.status == "pending"
        assert event.attempts == 0

        # Verify encrypted token
        encrypted_token = event.payload["encrypted_feedback_token"]

        token = decrypt_feedback_token(encrypted_token)

        assert token != encrypted_token
        assert hash_feedback_token(token) == ticket.feedback_token_hash

        # Verify notification payload
        assert event.payload == {
            "ticket_id": str(ticket_id),
            "requester_email": "employee@cogniflow.example",
            "question": "VPN?",
            "resolution": "Please reconnect to the VPN.",
            "status": "resolved",
            "encrypted_feedback_token": encrypted_token,
        }


def test_resolve_ticket_without_email(sessions):

    ticket_id = ticket_service.create_ticket(
        thread_id=uuid4(),
        question="VPN?",
    )

    with sessions() as db:

        ticket_service.start_ticket(db, ticket_id, actor=ServiceActor.N8N)

        ticket = ticket_service.resolve_ticket(
            db,
            ticket_id,
            resolution="Please reconnect to the VPN.",
            actor=ServiceActor.N8N,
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

        ticket_service.start_ticket(db, ticket_id, actor=ServiceActor.N8N)

        ticket_service.resolve_ticket(
            db,
            ticket_id,
            resolution="Please reconnect to the VPN.",
            actor=ServiceActor.N8N,
        )

        with pytest.raises(ticket_service.TicketStatusConflict):

            ticket_service.resolve_ticket(
                db,
                ticket_id,
                resolution="Another resolution.",
                actor=ServiceActor.N8N,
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


@pytest.fixture
def resolved_ticket(sessions):

    ticket_id = ticket_service.create_ticket(
        thread_id=uuid4(),
        question="VPN?",
        requester_email="employee@cogniflow.example",
    )

    with sessions() as db:

        ticket_service.start_ticket(db, ticket_id, actor=ServiceActor.N8N)

        ticket_service.resolve_ticket(
            db,
            ticket_id,
            resolution="Please reconnect to the VPN.",
            actor=ServiceActor.N8N,
        )

    with sessions() as db:

        event = db.scalars(
            select(OutboxEvent).where(
                OutboxEvent.ticket_id == ticket_id,
                OutboxEvent.event_type == "ticket.resolved",
            )
        ).one()

        token = decrypt_feedback_token(
            event.payload["encrypted_feedback_token"]
        )

    return ticket_id, token


@pytest.mark.parametrize("solved", [True, False])
@pytest.mark.usefixtures("as_admin")
def test_ticket_feedback(client, resolved_ticket, sessions, solved):
    ticket_id, token = resolved_ticket
    path = f"{URL}/{ticket_id}"

    response = client.post(
        path + "/feedback",
        json={"solved": solved, "feedback_token": token},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "closed"
    assert data["feedback_solved"] is solved
    assert data["feedback_at"] is not None
    assert "feedback_token" not in data
    assert "feedback_token_hash" not in data

    saved = client.get(path)
    assert saved.status_code == 200
    assert saved.json()["feedback_solved"] is solved
    assert saved.json()["status"] == "closed"
    assert saved.json()["feedback_at"] is not None

    with sessions() as db:
        ticket = db.get(Ticket, ticket_id)
        assert ticket.feedback_token_hash is None
        assert ticket.feedback_token_expires_at is None

        events = db.scalars(
            select(OutboxEvent).where(
                OutboxEvent.ticket_id == ticket_id,
                OutboxEvent.event_type == "knowledge.requested",
            )
        ).all()

        if solved:
            assert len(events) == 1
            assert events[0].status == "pending"
            assert events[0].attempts == 0
            assert events[0].payload == {}

        else:
            assert len(events) == 0
            
@pytest.mark.usefixtures("as_admin")
def test_duplicate_feedback(client, resolved_ticket):
    ticket_id, token = resolved_ticket
    path = f"{URL}/{ticket_id}"
    first = client.post(
        path + "/feedback",
        json={"solved": False, "feedback_token": token},
    )
    assert first.status_code == 200
    original = client.get(path).json()

    second = client.post(
        path + "/feedback",
        json={"solved": True, "feedback_token": token},
    )
    assert second.status_code == 403
    saved = client.get(path).json()
    assert saved["feedback_solved"] is False
    assert saved == original


@pytest.mark.parametrize("status", ["open", "in_progress", "closed"])
@pytest.mark.usefixtures("as_admin")
def test_feedback_without_issued_token(client, path, status):
    # The path fixture creates a ticket without a requester email.
    if status in ("in_progress", "closed"):
        assert client.post(path + "/start").status_code == 200

    if status == "closed":
        result = client.post(path + "/resolve", json={"resolution": "Fixed."})
        assert result.status_code == 200
        assert client.post(path + "/close").status_code == 200

    response = client.post(
        path + "/feedback",
        json={"solved": True, "feedback_token": "invalid-token"},
    )
    assert response.status_code == 403
    saved = client.get(path).json()
    assert saved["status"] == status
    assert saved["feedback_solved"] is None


def test_feedback_unknown_ticket(client):
    response = client.post(
        f"{URL}/{uuid4()}/feedback",
        json={"solved": True, "feedback_token": "test-token"},
    )
    assert response.status_code == 404


@pytest.mark.parametrize(
    "body, field",
    [
        ({}, "solved"),
        ({"solved": True}, "feedback_token"),
        ({"feedback_token": "test-token"}, "solved"),
        ({"solved": None, "feedback_token": "test-token"}, "solved"),
        ({"solved": "true", "feedback_token": "test-token"}, "solved"),
        ({"solved": "false", "feedback_token": "test-token"}, "solved"),
        ({"solved": 1, "feedback_token": "test-token"}, "solved"),
        ({"solved": 0, "feedback_token": "test-token"}, "solved"),
        ({"solved": True, "feedback_token": ""}, "feedback_token"),
        ({"solved": True, "feedback_token": None}, "feedback_token"),
        ({"solved": True, "feedback_token": "a" * 257}, "feedback_token"),
        ({"solved": True, "feedback_token": "test-token", "extra": 1}, "extra"),
    ],
)
def test_feedback_invalid_request(client, path, body, field):
    response = client.post(path + "/feedback", json=body)
    assert response.status_code == 422
    assert any(err["loc"][-1] == field for err in response.json()["detail"])


@pytest.mark.usefixtures("as_admin")
def test_feedback_wrong_token(client, resolved_ticket):
    ticket_id, _ = resolved_ticket
    path = f"{URL}/{ticket_id}"
    response = client.post(
        path + "/feedback",
        json={"solved": True, "feedback_token": "wrong-token"},
    )
    assert response.status_code == 403
    saved = client.get(path).json()
    assert saved["status"] == "resolved"
    assert saved["feedback_solved"] is None

@pytest.mark.usefixtures("as_admin")
def test_feedback_expired_token(client, resolved_ticket, sessions):
    ticket_id, token = resolved_ticket
    with sessions.begin() as db:
        ticket = db.get(Ticket, ticket_id)
        ticket.feedback_token_expires_at = datetime.now(UTC) - timedelta(days=1)

    path = f"{URL}/{ticket_id}"
    response = client.post(
        path + "/feedback",
        json={"solved": True, "feedback_token": token},
    )
    assert response.status_code == 403
    saved = client.get(path).json()
    assert saved["status"] == "resolved"
    assert saved["feedback_solved"] is None

@pytest.mark.usefixtures("as_admin")
def test_feedback_closed_ticket(client, resolved_ticket):
    ticket_id, token = resolved_ticket
    path = f"{URL}/{ticket_id}"
    assert client.post(path + "/close").status_code == 200
    response = client.post(
        path + "/feedback",
        json={"solved": True, "feedback_token": token},
    )
    assert response.status_code == 409
    assert client.get(path).json()["feedback_solved"] is None


def test_ticket_requester(sessions):

    thread = uuid4()

    with sessions.begin() as db:

        dept = Department(name="Finance")

        db.add(dept)
        db.flush()

        for email in ("a@example.com", "b@example.com"):

            db.add(
                Employee(
                    email=email,
                    full_name="Demo",
                    department_id=dept.id,
                    password_hash="unused",
                )
            )

        db.flush()

        a, b = db.scalars(
            select(Employee.id).order_by(Employee.email)
        ).all()

    create = ticket_service.create_ticket

    # Create ticket for employee A
    ticket_id = create(
        thread,
        "VPN?",
        department="IT",
        requester_id=a,
    )

    # Verify idempotency
    assert create(
        thread,
        "VPN?",
        requester_id=a,
    ) == ticket_id

    # Prevent employee B from reusing the same thread
    with pytest.raises(ticket_service.TicketStatusConflict):

        create(
            thread,
            "VPN?",
            requester_id=b,
        )

    # Verify persisted ticket
    with sessions() as db:

        ticket = db.get(Ticket, ticket_id)

        assert ticket.requester_id == a
        assert ticket.requester_email == "a@example.com"
        assert ticket.department == "IT"

        assert len(
            db.scalars(select(OutboxEvent)).all()
        ) == 1

def test_my_tickets_requires_login(client):

    assert client.get(
        f"{URL}/me"
    ).status_code == 401


@pytest.mark.parametrize(
    "role",
    ["employee", "support", "admin"]
)
def test_my_tickets(client, sessions, monkeypatch, role):

    with sessions.begin() as db:

        dept = Department(name="Finance")

        db.add(dept)
        db.flush()

        me = Employee(
            full_name="Demo",
            email="me@example.com",
            department_id=dept.id,
            password_hash="unused",
            role=role,
        )

        other = Employee(
            full_name="Other",
            email="other@example.com",
            department_id=dept.id,
            password_hash="unused",
        )

        db.add_all([me, other])
        db.flush()

        # Create personal, foreign and legacy tickets
        for owner, question in [
            (me.id, "Mine"),
            (other.id, "Other"),
            (None, "Legacy"),
        ]:

            db.add(
                Ticket(
                    thread_id=uuid4(),
                    requester_id=owner,
                    question=question,
                    department="IT",
                )
            )

    # Authenticate current employee
    monkeypatch.setitem(
        app.dependency_overrides,
        get_current_employee,
        lambda: me,
    )

    path = f"{URL}/me"

    response = client.get(path)

    assert response.status_code == 200

    assert [
        row["question"] for row in response.json()
    ] == ["Mine"]

    # Verify status filtering
    assert client.get(
        path,
        params={"status": "closed"},
    ).json() == []

    # Verify pagination
    assert client.get(
        path,
        params={"offset": 1},
    ).json() == []

    # Verify invalid limit
    assert client.get(
        path,
        params={"limit": 0},
    ).status_code == 422


@pytest.mark.parametrize(
    "role, team, owner, read, write",
    [
        ("employee", "Finance", True, 200, 404),
        ("employee", "Finance", False, 404, 404),
        ("support", "IT", False, 200, 200),
        ("support", "HR", False, 404, 404),
        ("support", "HR", True, 200, 404),
        ("admin", "HR", False, 200, 200),
    ],
)
def test_actor_access(
    client,
    sessions,
    monkeypatch,
    role,
    team,
    owner,
    read,
    write,
):

    # Configure test JWT secret
    key = token_hex(32)

    monkeypatch.setattr(
        settings,
        "jwt_secret_key",
        SecretStr(key),
    )

    # Create department and employee
    with sessions.begin() as db:

        dept = Department(
            id=uuid4(),
            name=team,
        )

        user = Employee(
            id=uuid4(),
            full_name="Test Employee",
            email="test@example.com",
            role=role,
            department_id=dept.id,
            password_hash="unused",
        )

        db.add_all([dept, user])

    # Generate access token
    now = datetime.now(UTC)

    token = jwt.encode(
        {
            "sub": str(user.id),
            "iat": now,
            "exp": now + timedelta(minutes=5),
        },
        key,
        algorithm="HS256",
    )

    headers = {
        "Authorization": f"Bearer {token}"
    }

    # Create IT ticket
    ticket_id = ticket_service.create_ticket(
        thread_id=uuid4(),
        question="My laptop cannot connect to VPN.",
        department="IT",
        requester_id=user.id if owner else None,
    )

    url = f"{URL}/{ticket_id}"

    # Verify read permission
    assert client.get(
        url,
        headers=headers,
    ).status_code == read

    # Verify start permission
    assert client.post(
        url + "/start",
        headers=headers,
    ).status_code == write

    # Verify resolve permission
    assert client.post(
        url + "/resolve",
        headers=headers,
        json={"resolution": "VPN configuration restored."},
    ).status_code == write

    # Verify close permission
    assert client.post(
        url + "/close",
        headers=headers,
    ).status_code == write

    # Verify persisted ticket status
    with sessions() as db:

        ticket = db.get(Ticket, ticket_id)

        assert ticket.status == (
            "closed" if write == 200 else "open"
        )

def test_n8n_ticket_access(client, path, monkeypatch):

    # Configure test service credentials
    key = token_hex(32)

    monkeypatch.setattr(
        settings,
        "n8n_api_key",
        SecretStr(key),
    )

    headers = {
        "X-N8N-API-Key": key
    }

    # Reject unauthenticated requests
    assert client.get(
        path
    ).status_code == 401

    # Reject invalid service credentials
    assert client.get(
        path,
        headers={"X-N8N-API-Key": "wrong"},
    ).status_code == 401

    # Reject mixed authentication methods
    assert client.get(
        path,
        headers={
            **headers,
            "Authorization": "Bearer invalid",
        },
    ).status_code == 400

    # Allow ticket retrieval
    assert client.get(
        path,
        headers=headers,
    ).status_code == 200

    # Prevent access to ticket lists
    assert client.get(
        URL,
        headers=headers,
    ).status_code == 401

    assert client.get(
        URL + "/me",
        headers=headers,
    ).status_code == 401

    # Allow ticket processing
    assert client.post(
        path + "/start",
        headers=headers,
    ).status_code == 200

    assert client.post(
        path + "/resolve",
        headers=headers,
        json={"resolution": "Fixed"},
    ).status_code == 200

    # Prevent direct ticket closure
    assert client.post(
        path + "/close",
        headers=headers,
    ).status_code == 404

    # Verify ticket remains resolved
    assert client.get(
        path,
        headers=headers,
    ).json()["status"] == "resolved"