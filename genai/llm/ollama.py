import httpx

from genai.llm.base import LLMProvider


class OllamaProvider(LLMProvider):

    def __init__(
        self,
        model: str = "qwen3:4b-instruct-2507-q4_K_M",
        base_url: str = "http://localhost:11434"
    ):
        self.model = model
        self.base_url = base_url.rstrip("/")

    def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
        response_format: dict | None = None
    ) -> str:

        messages = []

        if system_prompt:
            messages.append({
                "role": "system",
                "content": system_prompt
            })

        messages.append({
            "role": "user",
            "content": prompt
        })

        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "think": False
        }

        if response_format is not None:
            payload["format"] = response_format

        response = httpx.post(
            f"{self.base_url}/api/chat",
            json=payload,
            timeout=120.0
        )

        response.raise_for_status()

        data = response.json()

        return data["message"]["content"]