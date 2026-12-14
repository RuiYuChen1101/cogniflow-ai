from unittest.mock import Mock
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend.config import settings
from backend.database import get_db
from backend.main import app
from backend.models import Base, Document


@pytest.fixture
def document_client(tmp_path, monkeypatch):

    # Create a temporary database
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool
    )

    Base.metadata.create_all(engine)

    # Replace the real database session
    def override_get_db():
        with Session(engine) as session:
            yield session

    monkeypatch.setitem(
        app.dependency_overrides,
        get_db,
        override_get_db
    )

    # Replace the real upload directory
    monkeypatch.setattr(
        settings,
        "upload_dir",
        tmp_path
    )

    # Prevent real background processing
    monkeypatch.setattr(
        "backend.documents.process_document_task",
        Mock()
    )


    try:
        with TestClient(app) as client:
            yield client, engine, tmp_path
    finally:
        engine.dispose()


def test_upload_document(document_client):

    client, engine, upload_dir = document_client

    response = client.post(
        "/api/documents",
        files={
            "file": (
                "vpn_guide.txt",
                b"VPN configuration guide",
                "text/plain"
            )
        },
        data={"department": "IT"}
    )

    assert response.status_code == 201

    result = response.json()

    assert result["filename"] == "vpn_guide.txt"
    assert result["department"] == "IT"
    assert result["status"] == "pending"

    # Check the saved file
    saved_file = upload_dir / f"{result['id']}.txt"

    assert saved_file.exists()
    assert saved_file.read_bytes() == b"VPN configuration guide"

    # Check the database record
    with Session(engine) as db:

        document = db.scalar(select(Document))

        assert document is not None
        assert document.filename == "vpn_guide.txt"
        assert document.status == "pending"
        assert str(document.id) == result["id"]


def test_invalid_file_format(document_client):

    client, _, _ = document_client

    response = client.post(
        "/api/documents",
        files={
            "file": ("program.exe", b"test content")
        },
        data={"department": "IT"}
    )

    assert response.status_code == 400


def test_empty_document(document_client):

    client, _, _ = document_client

    response = client.post(
        "/api/documents",
        files={
            "file": ("empty.txt", b"")
        },
        data={"department": "IT"}
    )

    assert response.status_code == 400


def test_upload_triggers_processing(document_client, monkeypatch):

    client, _, _ = document_client

    mock_task = Mock()

    monkeypatch.setattr(
        "backend.documents.process_document_task",
        mock_task
    )

    response = client.post(
        "/api/documents",
        files={"file": ("vpn.txt", b"Install VPN.", "text/plain")},
        data={"department": "IT"}
    )

    assert response.status_code == 201

    document_id = UUID(response.json()["id"])

    mock_task.assert_called_once_with(document_id)


def test_get_document(document_client):

    client, _, _ = document_client

    upload = client.post(
        "/api/documents",
        files={"file": ("vpn.txt", b"Install VPN.", "text/plain")},
        data={"department": "IT"}
    )

    assert upload.status_code == 201

    document_id = upload.json()["id"]

    response = client.get(f"/api/documents/{document_id}")

    assert response.status_code == 200
    assert response.json() == upload.json()


def test_get_document_not_found(document_client):

    client, _, _ = document_client

    response = client.get(
        "/api/documents/00000000-0000-0000-0000-000000000001"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Document not found"