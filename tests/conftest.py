from uuid import uuid4

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr

from backend.core.config import settings
from genai.retrieval.models import RetrievedChunk


@pytest.fixture
def chunks():

    document_id = uuid4()

    return [
        	RetrievedChunk(
            point_id=str(uuid4()),
            document_id=document_id,
            filename="vpn_guide.pdf",
            department="IT",
            page=0,
            section="5. Multi-Factor Authentication",
            chunk_index=4,
            start_index=1207,
            text="Codes expire after 30 seconds.",
            score=0.79
        ),
        	RetrievedChunk(
            point_id=str(uuid4()),
            document_id=document_id,
            filename="vpn_guide.pdf",
            department="IT",
            page=1,
            section="7. Password and Account Policy",
            chunk_index=7,
            start_index=185,
            text="Passwords need 12 characters.",
            score=0.68
        )
    ]


@pytest.fixture
def feedback_key(monkeypatch):

    key = Fernet.generate_key().decode("utf-8")

    monkeypatch.setattr(
        settings,
        "feedback_encryption_key",
        SecretStr(key),
    )