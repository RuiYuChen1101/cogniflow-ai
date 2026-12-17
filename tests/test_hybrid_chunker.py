from langchain_core.documents import Document

from genai.ingestion.hybrid_chunker import hybrid_chunk_documents


def test_hybrid_chunk_documents(monkeypatch):

    documents = [
        Document(
            page_content=(
                "1. Overview\n"
                "Welcome to the company.\n"
                "2. Troubleshooting\n"
                "Check the network. "
                "Restart the router. "
                "Verify your password. "
                "Reset your credentials."
            ),
            metadata={"page": 0, "source": "test.txt"}
        )
    ]

    def mock_embed_texts(texts, task):

        assert task == "clustering"

        return [
            [0.0, 1.0]
            if "password" in text or "credentials" in text
            else [1.0, 0.0]
            for text in texts
        ]

    monkeypatch.setattr(
        "genai.ingestion.chunker.embed_texts",
        mock_embed_texts
    )

    chunks = hybrid_chunk_documents(documents)

    assert len(chunks) == 3

    assert chunks[0].metadata["section"] == "1. Overview"
    assert chunks[1].metadata["section"] == "2. Troubleshooting"
    assert chunks[2].metadata["section"] == "2. Troubleshooting"

    assert chunks[1].metadata["split_reason"] == "semantic"

    assert chunks[2].page_content == (
        "Verify your password. Reset your credentials."
    )

    for index, chunk in enumerate(chunks):

        assert chunk.metadata["chunk_index"] == index
        assert chunk.metadata["source"] == "test.txt"
        assert chunk.metadata["page"] == 0

        start = chunk.metadata["start_index"]
        end = start + len(chunk.page_content)

        assert documents[0].page_content[start:end] == chunk.page_content