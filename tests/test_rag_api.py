from unittest.mock import Mock, patch

import httpx
import pytest
from fastapi.testclient import TestClient
from qdrant_client.http.exceptions import ResponseHandlingException
from sqlalchemy.exc import SQLAlchemyError

from backend.db.database import get_db
from backend.main import app
from genai.llm.factory import get_llm_provider


@pytest.fixture
def api(monkeypatch):

    db = Mock()

    provider = Mock()

    monkeypatch.setitem(
        app.dependency_overrides,
        get_db,
        lambda: db
    )

    monkeypatch.setitem(
        app.dependency_overrides,
        get_llm_provider,
        lambda: provider
    )

    with TestClient(app) as client:

        yield client, provider


def test_success(api, chunks):

    client, provider = api

    provider.generate.return_value = (
        '{"answer":"30 seconds","answerable":true,"citations":[1]}'
    )

    with patch(
        "backend.services.rag_service.retrieve_indexed_sources",
        return_value=chunks
    ) as retrieve:

        response = client.post(
            "/api/rag",
            json={
                "question": " How long? ",
                "department": " IT "
            }
        )

    assert response.status_code == 200

    assert response.json() == {
        "answer": "30 seconds",
        "answerable": True,
        "sources": [
            chunks[0].model_dump(mode="json")
        ]
    }

    args = retrieve.call_args.kwargs

    assert args["top_k"] == 3

    assert args["department"] == "IT"

    assert args["question"] == "How long?"


def test_no_documents(api):

    client, provider = api

    with patch(
        "backend.services.rag_service.retrieve_indexed_sources",
        return_value=[]
    ):

        response = client.post(
            "/api/rag",
            json={
                "question": "VPN?",
                "department": "HR"
            }
        )

    assert response.status_code == 200

    assert response.json()["answerable"] is False

    assert response.json()["sources"] == []

    provider.generate.assert_not_called()


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"question": " "},
        {"question": "x" * 2001},
        {"question": "VPN?", "department": " "},
        {"question": "VPN?", "top_k": 0},
        {"question": "VPN?", "top_k": 11},
        {"question": "VPN?", "unknown": 1}
    ]
)
def test_validation(api, body):

    with patch(
        "backend.api.rag.generate_rag_answer"
    ) as generate:

        response = api[0].post(
            "/api/rag",
            json=body
        )

    assert response.status_code == 422

    generate.assert_not_called()


@pytest.mark.parametrize(
    "error,status",
    [
        (
            httpx.ReadTimeout("internal_info"),
            504
        ),
        (
            httpx.ConnectError("internal_info"),
            502
        ),
        (
            SQLAlchemyError("internal_info"),
            503
        ),
        (
            ResponseHandlingException(
                RuntimeError("internal_info")
            ),
            503
        ),
        (
            ValueError("internal_info"),
            502
        )
    ]
)
def test_failure_status(api, error, status):

    with patch(
        "backend.api.rag.generate_rag_answer",
        side_effect=error
    ):

        response = api[0].post(
            "/api/rag",
            json={
                "question": "VPN?"
            }
        )

    assert response.status_code == status

    assert "internal_info" not in response.text