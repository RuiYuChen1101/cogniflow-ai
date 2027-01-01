from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    app_name: str = "Cogniflow AI"
    app_env: str = "development"

    llm_provider: str = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    llm_model: str = "qwen3:4b-instruct-2507-q4_K_M"
    embedding_model: str = "nomic-embed-text"

    openai_api_key: str = ""

    # PostgreSQL
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "cogniflow"
    postgres_user: str = "cogniflow"
    postgres_password: str = "cogniflow_dev"

    # Qdrant
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "enterprise_knowledge"

    # n8n
    n8n_webhook_url: str = "http://localhost:5678/webhook/ticket-created"
    n8n_resolved_webhook_url: str = (
        "http://localhost:5678/webhook/ticket-resolved"
    )
    n8n_webhook_token: SecretStr = SecretStr("")
    n8n_api_key: SecretStr = SecretStr("")

    feedback_encryption_key: SecretStr = SecretStr("")

    knowledge_question_threshold: float = Field(
        default=0.80,
        ge=0.0,
        le=1.0,
    )

    knowledge_solution_threshold: float = Field(
        default=0.85,
        ge=0.0,
        le=1.0,
    )

    # JWT Authentication
    jwt_secret_key: SecretStr = SecretStr("")
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )
    
    upload_dir: Path = Path("data/uploads")

settings = Settings()