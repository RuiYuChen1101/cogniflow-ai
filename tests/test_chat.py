import httpx
from fastapi.testclient import TestClient

from backend.main import app
from genai.llm.base import LLMProvider
from genai.llm.factory import get_llm_provider

client = TestClient(app)


class MockLLMProvider(LLMProvider):

    def generate(
        self,
        prompt: str,
        system_prompt: str | None = None
    ) -> str:
        assert system_prompt is not None

        return f"Mock answer: {prompt}"


class FailingLLMProvider(LLMProvider):

    def generate(
        self,
        prompt: str,
        system_prompt: str | None = None
    ) -> str:
        raise httpx.ConnectError("Connection failed")


def test_chat(monkeypatch):

    monkeypatch.setitem(
        app.dependency_overrides,
        get_llm_provider,
        MockLLMProvider
    )

    response = client.post(
        "/api/chat",
        json={"message": "What is RAG?"}
    )

    assert response.status_code == 200
    assert response.json() == {
        "answer": "Mock answer: What is RAG?"
    }


def test_empty_message():

    response = client.post(
        "/api/chat",
        json={"message": ""}
    )

    assert response.status_code == 422


def test_llm_unavailable(monkeypatch):

    monkeypatch.setitem(
        app.dependency_overrides,
        get_llm_provider,
        FailingLLMProvider
    )

    response = client.post(
        "/api/chat",
        json={"message": "Hello"}
    )

    assert response.status_code == 503