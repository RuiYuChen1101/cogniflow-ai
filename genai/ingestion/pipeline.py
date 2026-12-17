from pathlib import Path
from uuid import UUID

from genai.embeddings.ollama import embed_texts
from genai.ingestion.hybrid_chunker import hybrid_chunk_documents
from genai.ingestion.loader import load_document
from genai.vectorstore.qdrant import (
    delete_stale_document_points,
    ensure_collection,
    get_qdrant_client,
    upsert_chunks,
)


def ingest_document(
    file_path: Path,
    document_id: UUID,
    filename: str,
    department: str
) -> int:

    documents = load_document(file_path)

    chunks = hybrid_chunk_documents(documents)

    if not chunks:
        raise ValueError("No chunks generated from document")

    chunk_texts = [chunk.page_content for chunk in chunks]

    vectors = embed_texts(
        chunk_texts,
        task="search_document"
    )

    client = get_qdrant_client()

    try:

        ensure_collection(client)

        count = upsert_chunks(
            client,
            chunks,
            vectors,
            document_id,
            filename,
            department
        )

        delete_stale_document_points(
            client,
            document_id,
            count
        )

        return count

    finally:
        client.close()