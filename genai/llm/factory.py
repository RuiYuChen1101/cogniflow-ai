from backend.core.config import settings
from genai.llm.base import LLMProvider
from genai.llm.ollama import OllamaProvider


def get_llm_provider() -> LLMProvider:

    if settings.llm_provider == "ollama":
        return OllamaProvider(
            model=settings.llm_model,
            base_url=settings.ollama_base_url
        )

    raise ValueError(
        f"Unsupported LLM provider: {settings.llm_provider}"
    )