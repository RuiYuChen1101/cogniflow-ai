from pathlib import Path

import pytest
from langchain_core.documents import Document

from genai.ingestion.chunker import chunk_documents
from genai.ingestion.loader import load_document


def test_load_text_document(tmp_path):

    file_path = tmp_path / "guide.txt"

    file_path.write_text(
        "VPN configuration guide",
        encoding="utf-8"
    )

    documents = load_document(file_path)

    assert len(documents) == 1
    assert documents[0].page_content == "VPN configuration guide"


def test_unsupported_document(tmp_path):

    file_path = tmp_path / "program.exe"
    file_path.write_bytes(b"test")

    with pytest.raises(ValueError):
        load_document(file_path)


def test_empty_document(tmp_path):

    file_path = tmp_path / "empty.txt"
    file_path.write_text("   ", encoding="utf-8")

    with pytest.raises(ValueError):
        load_document(file_path)


def test_load_pdf_document():

    file_path = Path("sample_data/it/vpn_guide.pdf")

    documents = load_document(file_path)

    assert len(documents) >= 1

    full_text = "\n".join(
        document.page_content
        for document in documents
    )

    # Normalize whitespace
    full_text = " ".join(full_text.split())

    assert "Corporate VPN Guide" in full_text
    assert documents[0].metadata["page"] == 0


def test_semantic_chunk_documents(monkeypatch):

    documents = [
        Document(
            page_content=(
                "Install the VPN client. "
                "Connect to the VPN server. "
                "Employees have annual leave. "
                "Submit vacation requests."
            ),
            metadata={
                "source": "test.txt",
                "department": "IT"
            }
        )
    ]

    def mock_embed_texts(texts, task):
        return [
            [1.0, 0.0],
            [1.0, 0.0],
            [0.0, 1.0],
            [0.0, 1.0]
        ]

    monkeypatch.setattr(
        "genai.ingestion.chunker.embed_texts",
        mock_embed_texts
    )

    chunks = chunk_documents(
        documents,
        similarity_threshold=0.6
    )

    assert len(chunks) == 2

    assert chunks[0].page_content == (
        "Install the VPN client. Connect to the VPN server."
    )

    assert chunks[1].page_content == (
        "Employees have annual leave. Submit vacation requests."
    )

    assert chunks[0].metadata["split_reason"] == "semantic"
    assert chunks[1].metadata["split_reason"] == "end"

    for index, chunk in enumerate(chunks):
        assert chunk.metadata["source"] == "test.txt"
        assert chunk.metadata["department"] == "IT"
        assert chunk.metadata["chunk_index"] == index