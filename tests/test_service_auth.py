import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from backend.api.service_auth import require_n8n_service
from backend.core.config import settings

TEST_KEY = "a" * 64


@pytest.mark.parametrize(
    "configured, supplied, expected",
    [
        (TEST_KEY, TEST_KEY, 200),
        (TEST_KEY, None, 401),
        (TEST_KEY, "b" * 64, 401),
        ("", None, 503),
        ("short", "short", 503),
    ],
)
def test_n8n_service(
    monkeypatch,
    configured,
    supplied,
    expected,
):

    monkeypatch.setattr(
        settings,
        "n8n_api_key",
        SecretStr(configured),
    )

    app = FastAPI()

    @app.get(
        "/check",
        dependencies=[Depends(require_n8n_service)],
    )
    def check():
        return {"ok": True}

    headers = (
        {"X-N8N-API-Key": supplied}
        if supplied
        else {}
    )

    with TestClient(app) as client:

        response = client.get(
            "/check",
            headers=headers,
        )

    assert response.status_code == expected