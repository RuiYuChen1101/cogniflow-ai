from unittest.mock import patch
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from langgraph.types import Command
from sqlalchemy.exc import SQLAlchemyError

from backend.api.auth import get_current_employee
from backend.api.workflows import get_workflow
from backend.db.models import Employee
from backend.main import app
from backend.services.rag_service import RAGResult
from backend.workflows.support_workflow import build_workflow

REQUESTER_ID = uuid4()
URL = "/api/workflows"


@pytest.fixture
def ticket():

    with patch("backend.workflows.support_workflow.create_ticket", return_value=uuid4()) as mock:
        yield mock


@pytest.fixture
def rag(ticket):
    with (
        patch("backend.workflows.support_workflow.SessionLocal"),
        patch("backend.workflows.support_workflow.get_llm_provider"),
        patch("backend.workflows.support_workflow.generate_rag_answer") as mock,
    ):
        mock.return_value = RAGResult(
            answer="Unknown",
            answerable=False,
            sources=[],
        )
        yield mock


@pytest.fixture
def client(rag):

    graph = build_workflow()

    with (
        patch.dict(
            app.dependency_overrides,
            {
                get_workflow: lambda: graph,
                get_current_employee: lambda: Employee(
                    id=REQUESTER_ID
                ),
            },
        ),
        TestClient(app) as test_client,
    ):
        yield test_client


@pytest.mark.parametrize(
    "approved, expected",
    [
        (True, "ticket_requested"),
        (False, "declined"),
    ],
)
def test_interrupt_and_resume(rag, approved, expected):

    graph = build_workflow()

    config = {"configurable": {"thread_id": str(uuid4())}}

    state = {
        "requester_id": str(REQUESTER_ID),
        "question": "Vacation days?",
        "department": "IT",
        "top_k": 2,
    }

    paused = graph.invoke(state, config=config)

    assert paused["__interrupt__"][0].value["answer"] == "Unknown"

    snapshot = graph.get_state(config)

    assert snapshot.next == ("confirm",)
    assert snapshot.values["question"] == state["question"]
    assert snapshot.values["answerable"] is False

    assert rag.call_args.kwargs["department"] == "IT"
    assert rag.call_args.kwargs["top_k"] == 2

    result = graph.invoke(
        Command(
            resume={
                "approved": approved
            }
        ),
        config=config,
    )

    assert result["status"] == expected
    assert graph.get_state(config).next == ()

    rag.assert_called_once()


@pytest.mark.parametrize(
    "fields",
    [
        {},
        {"department": None},
    ],
)
def test_answered(client, rag, chunks, fields):

    source = chunks[1]

    rag.return_value = RAGResult(
        answer="12 characters",
        answerable=True,
        sources=[source],
    )

    response = client.post(
        URL,
        json={
            "question": "Password length?",
            **fields,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "answered"
    assert data["answerable"] is True
    assert data["answer"] == "12 characters"

    assert data["sources"] == [source.model_dump(mode="json")]

    assert data["confirmation_message"] is None

    assert rag.call_args.kwargs["department"] is None
    assert rag.call_args.kwargs["top_k"] == 3

    path = f"{URL}/{data['thread_id']}/resume"

    assert (
        client.post(
            path,
            json={
            "approved": True
        },
        ).status_code
        == 409
    )


@pytest.mark.parametrize(
    "approved, expected",
    [
        (True, "ticket_requested"),
        (False, "declined"),
    ],
)
def test_confirmation_api(client, rag, approved, expected, ticket):

    start = client.post(
        URL,
        json={"question": "Vacation days?"},
    )

    assert start.status_code == 200

    data = start.json()

    assert data["status"] == "waiting_confirmation"
    assert data["confirmation_message"]
    assert data["sources"] == []
    assert data["ticket_id"] is None

    ticket.assert_not_called()

    path = f"{URL}/{data['thread_id']}/resume"

    assert (
        client.post(
            path,
            json={"approved": "false"},
        ).status_code
        == 422
    )

    response = client.post(
        path,
        json={
            "approved": approved
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert result["thread_id"] == data["thread_id"]
    assert result["status"] == expected
    assert result["confirmation_message"] is None

    if approved:
        assert result["ticket_id"] == str(ticket.return_value)

        ticket.assert_called_once()

        assert str(ticket.call_args.kwargs["thread_id"]) == data["thread_id"]

        assert ticket.call_args.kwargs["question"] == "Vacation days?"
        assert ticket.call_args.kwargs["requester_id"] == REQUESTER_ID

    else:
        assert result["ticket_id"] is None

        ticket.assert_not_called()

    assert (
        client.post(
            path,
            json={
            "approved": approved
        },
        ).status_code
        == 409
    )

    assert ticket.call_count == int(approved)

    rag.assert_called_once()


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"question": "   "},
        {"question": "VPN?", "top_k": 0},
        {"question": "VPN?", "top_k": 11},
        {"question": "VPN?", "requester_id": str(uuid4())},
    ],
    
)
def test_invalid_request(client, rag, body):

    response = client.post(URL, json=body)

    assert response.status_code == 422

    rag.assert_not_called()


def test_unknown_thread(client):

    response = client.post(
        f"{URL}/{uuid4()}/resume",
        json={
            "approved": True
        },
    )

    assert response.status_code == 404

    response = client.post(
        f"{URL}/bad-id/resume",
        json={
            "approved": True
        },
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "error, code",
    [
        (ValueError("Invalid response"), 502),
        (SQLAlchemyError("Database unavailable"), 503),
        (httpx.ReadTimeout("Timeout"), 504),
    ],
)
def test_service_errors(client, rag, error, code):

    rag.side_effect = error

    response = client.post(
        URL,
        json={"question": "VPN?"},
    )

    assert response.status_code == code


@pytest.mark.parametrize(
    "body",
    [
        {"approved": True, "requester_id": str(uuid4())},
        {"approved": True, "requester_email": "a@example.com"},
        {"approved": True, "requester_email": "invalid-email"},
        {"approved": True, "requester_email": ""},
    ],
)
def test_reject_requester_fields(client, rag, ticket, body):

    start = client.post(
        URL,
        json={"question": "Vacation days?"},
    )

    thread_id = start.json()["thread_id"]

    response = client.post(
        f"{URL}/{thread_id}/resume",
        json=body,
    )

    assert response.status_code == 422

    ticket.assert_not_called()

def test_foreign_resume(client, ticket):

    # Employee A starts a workflow
    start = client.post(
        URL,
        json={"question": "VPN?"},
    )

    path = f"{URL}/{start.json()['thread_id']}/resume"

    # Employee B attempts to resume the workflow
    with patch.dict(
        app.dependency_overrides,
        {
            get_current_employee: lambda: Employee(
                id=uuid4()
            ),
        },
    ):

        for approved in (True, False):

            response = client.post(
                path,
                json={"approved": approved},
            )

            assert response.status_code == 404

    ticket.assert_not_called()

    # Employee A resumes the original workflow
    response = client.post(
        path,
        json={"approved": True},
    )

    assert response.status_code == 200

    assert ticket.call_args.kwargs["requester_id"] == REQUESTER_ID