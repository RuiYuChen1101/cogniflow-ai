from unittest.mock import Mock
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.core.config import settings
from backend.db.models import Base, Document
from backend.services import document_service


@pytest.fixture
def service_db(tmp_path, monkeypatch):

    engine = create_engine("sqlite:///:memory:")

    Base.metadata.create_all(engine)

    session_factory = sessionmaker(
        bind=engine,
        expire_on_commit=False
    )

    monkeypatch.setattr(
        document_service,
        "SessionLocal",
        session_factory
    )

    monkeypatch.setattr(settings, "upload_dir", tmp_path)

    document_id = uuid4()

    with session_factory() as db:

        document = Document(
            id=document_id,
            filename="vpn_guide.pdf",
            department="IT",
            status="pending",
            file_hash="a" * 64
        )

        db.add(document)
        db.commit()

    try:
        yield session_factory, document_id, tmp_path

    finally:
        engine.dispose()


@pytest.mark.parametrize("initial_status", ["pending", "failed"])
def test_process_document_success(
    service_db,
    monkeypatch,
    initial_status
):

    session_factory, document_id, upload_dir = service_db

    with session_factory() as db:

        document = db.get(Document, document_id)
        document.status = initial_status
        db.commit()

    def mock_ingest(**kwargs):

        with session_factory() as db:

            document = db.get(Document, document_id)

            assert document.status == "processing"

        return 10

    mock_pipeline = Mock(side_effect=mock_ingest)

    monkeypatch.setattr(
        document_service,
        "ingest_document",
        mock_pipeline
    )

    count = document_service.process_document(document_id)

    assert count == 10

    mock_pipeline.assert_called_once_with(
        file_path=upload_dir / f"{document_id}.pdf",
        document_id=document_id,
        filename="vpn_guide.pdf",
        department="IT"
    )

    with session_factory() as db:

        document = db.get(Document, document_id)

        assert document.status == "indexed"


def test_process_document_failure(service_db, monkeypatch):

    session_factory, document_id, _ = service_db

    mock_pipeline = Mock(
        side_effect=RuntimeError("Embedding failed")
    )

    monkeypatch.setattr(
        document_service,
        "ingest_document",
        mock_pipeline
    )

    with pytest.raises(RuntimeError, match="Embedding failed"):

        document_service.process_document(document_id)

    with session_factory() as db:

        document = db.get(Document, document_id)

        assert document.status == "failed"


@pytest.mark.parametrize("status", ["processing", "indexed"])
def test_process_document_invalid_status(
    service_db,
    monkeypatch,
    status
):

    session_factory, document_id, _ = service_db

    with session_factory() as db:

        document = db.get(Document, document_id)
        document.status = status
        db.commit()

    mock_pipeline = Mock()

    monkeypatch.setattr(
        document_service,
        "ingest_document",
        mock_pipeline
    )

    with pytest.raises(ValueError, match="Document cannot be processed"):

        document_service.process_document(document_id)

    mock_pipeline.assert_not_called()

    with session_factory() as db:

        assert db.get(Document, document_id).status == status


def test_process_document_not_found(service_db, monkeypatch):

    mock_pipeline = Mock()

    monkeypatch.setattr(
        document_service,
        "ingest_document",
        mock_pipeline
    )

    with pytest.raises(ValueError, match="Document not found"):

        document_service.process_document(uuid4())

    mock_pipeline.assert_not_called()