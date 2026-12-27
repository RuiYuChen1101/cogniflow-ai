import httpx

from genai.llm.ollama import OllamaProvider


def test_ollama_generate(monkeypatch):

    def mock_post(url, json, timeout):

        assert url == "http://localhost:11434/api/chat"
        assert json["model"] == "qwen3:4b-instruct-2507-q4_K_M"
        assert json["messages"][0]["content"] == "Hello"

        return httpx.Response(
            status_code=200,
            json={
                "message": {
                    "role": "assistant",
                    "content": "Hello! How can I help you?"
                }
            },
            request=httpx.Request("POST", url)
        )

    monkeypatch.setattr(httpx, "post", mock_post)

    provider = OllamaProvider()

    result = provider.generate("Hello")

    assert result == "Hello! How can I help you?"
    

def test_ollama_system_prompt(monkeypatch):

    def mock_post(url, json, timeout):

        assert json["messages"] == [
            {
                "role": "system",
                "content": "You are an enterprise assistant."
            },
            {
                "role": "user",
                "content": "Hello"
            }
        ]

        return httpx.Response(
            status_code=200,
            json={
                "message": {
                    "content": "Hello!"
                }
            },
            request=httpx.Request("POST", url)
        )

    monkeypatch.setattr(httpx, "post", mock_post)

    provider = OllamaProvider()

    result = provider.generate(
        prompt="Hello",
        system_prompt="You are an enterprise assistant."
    )

    assert result == "Hello!"