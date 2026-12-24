from unittest.mock import Mock
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend.core.config import settings
from backend.db.database import get_db
from backend.db.models import Base, Document
from backend.main import app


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
        "backend.api.documents.process_document_task",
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
        "backend.api.documents.process_document_task",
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

def test_delete_document(document_client, monkeypatch):

    client, engine, upload_dir = document_client

    upload = client.post(
        "/api/documents",
        files={"file": ("vpn.txt", b"VPN guide")},
        data={"department": "IT"}
    )

    assert upload.status_code == 201

    document_id = UUID(upload.json()["id"])

    with Session(engine) as db:
        document = db.get(Document, document_id)
        document.status = "indexed"
        db.commit()

    mock_client = Mock()
    mock_client.collection_exists.return_value = True

    mock_delete = Mock()

    monkeypatch.setattr(
        "backend.api.documents.get_qdrant_client",
        Mock(return_value=mock_client)
    )

    monkeypatch.setattr(
        "backend.api.documents.delete_document_points",
        mock_delete
    )

    response = client.delete(
        f"/api/documents/{document_id}"
    )

    assert response.status_code == 204

    mock_delete.assert_called_once_with(
        mock_client,
        document_id
    )

    mock_client.close.assert_called_once()

    with Session(engine) as db:
        assert db.get(Document, document_id) is None

    assert not (upload_dir / f"{document_id}.txt").exists()

def test_delete_processing_document(document_client):

    client, engine, _ = document_client

    upload = client.post(
        "/api/documents",
        files={"file": ("vpn.txt", b"VPN guide")},
        data={"department": "IT"}
    )

    assert upload.status_code == 201

    document_id = UUID(upload.json()["id"])

    with Session(engine) as db:
        document = db.get(Document, document_id)
        document.status = "processing"
        db.commit()

    response = client.delete(
        f"/api/documents/{document_id}"
    )

    assert response.status_code == 409

def test_delete_document_not_found(document_client):

    client, _, _ = document_client

    response = client.delete(
        "/api/documents/"
        "00000000-0000-0000-0000-000000000001"
    )

    assert response.status_code == 404

def test_delete_document_failure(document_client, monkeypatch):

    client, engine, upload_dir = document_client

    upload = client.post(
        "/api/documents",
        files={"file": ("vpn.txt", b"VPN guide")},
        data={"department": "IT"}
    )

    assert upload.status_code == 201

    document_id = UUID(upload.json()["id"])

    with Session(engine) as db:
        document = db.get(Document, document_id)
        document.status = "indexed"
        db.commit()

    monkeypatch.setattr(
        "backend.api.documents.get_qdrant_client",
        Mock(side_effect=RuntimeError("Qdrant unavailable"))
    )

    response = client.delete(
        f"/api/documents/{document_id}"
    )

    assert response.status_code == 503

    with Session(engine) as db:
        document = db.get(Document, document_id)

        assert document is not None
        assert document.status == "deleting"

    assert (upload_dir / f"{document_id}.txt").exists()

def test_list_documents(document_client):

    client, _, _ = document_client

    for department in ["IT", "HR"]:

        upload = client.post(
            "/api/documents",
            files={"file": ("guide.txt", b"Company guide")},
            data={"department": department}
        )

        assert upload.status_code == 201

    response = client.get("/api/documents")

    assert response.status_code == 200
    assert len(response.json()) == 2

    assert {
        document["department"]
        for document in response.json()
    } == {"IT", "HR"}

def test_list_documents_by_department(document_client):

    client, _, _ = document_client

    for department in ["IT", "HR"]:

        upload = client.post(
            "/api/documents",
            files={"file": ("guide.txt", b"Company guide")},
            data={"department": department}
        )

        assert upload.status_code == 201

    response = client.get(
        "/api/documents?department=IT"
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["department"] == "IT"

def test_list_documents_pagination(document_client):

    client, _, _ = document_client

    for i in range(3):

        upload = client.post(
            "/api/documents",
            files={
                "file": (
                    f"document_{i}.txt",
                    f"Document content {i}".encode()
                )
            },
            data={"department": "IT"}
        )

        assert upload.status_code == 201

    first = client.get(
        "/api/documents?limit=2&offset=0"
    )

    second = client.get(
        "/api/documents?limit=2&offset=2"
    )

    assert first.status_code == 200
    assert second.status_code == 200

    assert len(first.json()) == 2
    assert len(second.json()) == 1

    first_ids = {
        document["id"] for document in first.json()
    }

    second_ids = {
        document["id"] for document in second.json()
    }

    assert first_ids.isdisjoint(second_ids)