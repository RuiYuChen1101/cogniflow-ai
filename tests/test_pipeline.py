from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

import pytest
from langchain_core.documents import Document

from genai.ingestion import pipeline


@pytest.fixture
def pipeline_dependencies(monkeypatch):

    documents = [
        Document(page_content="Install the VPN client.")
    ]

    chunks = [
        Document(
            page_content="Install the VPN client.",
            metadata={"chunk_index": 0, "start_index": 0}
        )
    ]

    vectors = [[1.0] + [0.0] * 767]

    client = Mock()

    mocks = {
        "load_document": Mock(return_value=documents),
        "hybrid_chunk_documents": Mock(return_value=chunks),
        "embed_texts": Mock(return_value=vectors),
        "get_qdrant_client": Mock(return_value=client),
        "ensure_collection": Mock(),
        "upsert_chunks": Mock(return_value=1)
    }

    for name, mock in mocks.items():
        monkeypatch.setattr(pipeline, name, mock)

    return mocks, client


def test_ingest_document(pipeline_dependencies):

    mocks, client = pipeline_dependencies

    document_id = uuid4()
    file_path = Path("vpn_guide.pdf")

    count = pipeline.ingest_document(
        file_path,
        document_id,
        "vpn_guide.pdf",
        "IT"
    )

    assert count == 1

    mocks["load_document"].assert_called_once_with(file_path)

    mocks["hybrid_chunk_documents"].assert_called_once_with(
        mocks["load_document"].return_value
    )

    mocks["embed_texts"].assert_called_once_with(
        ["Install the VPN client."],
        task="search_document"
    )

    mocks["get_qdrant_client"].assert_called_once_with()

    mocks["ensure_collection"].assert_called_once_with(client)

    mocks["upsert_chunks"].assert_called_once_with(
        client,
        mocks["hybrid_chunk_documents"].return_value,
        mocks["embed_texts"].return_value,
        document_id,
        "vpn_guide.pdf",
        "IT"
    )

    client.close.assert_called_once()


def test_ingest_empty_chunks(pipeline_dependencies):

    mocks, _ = pipeline_dependencies

    mocks["hybrid_chunk_documents"].return_value = []

    with pytest.raises(ValueError, match="No chunks generated"):

        pipeline.ingest_document(
            Path("vpn_guide.pdf"),
            uuid4(),
            "vpn_guide.pdf",
            "IT"
        )

    mocks["embed_texts"].assert_not_called()
    mocks["get_qdrant_client"].assert_not_called()


def test_ingest_closes_client_on_failure(pipeline_dependencies):

    mocks, client = pipeline_dependencies

    mocks["upsert_chunks"].side_effect = RuntimeError(
        "Qdrant unavailable"
    )

    with pytest.raises(RuntimeError, match="Qdrant unavailable"):

        pipeline.ingest_document(
            Path("vpn_guide.pdf"),
            uuid4(),
            "vpn_guide.pdf",
            "IT"
        )

    client.close.assert_called_once()