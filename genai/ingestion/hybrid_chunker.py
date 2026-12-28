from langchain_core.documents import Document

from genai.ingestion.chunker import chunk_documents
from genai.ingestion.section_splitter import split_sections


def hybrid_chunk_documents(
    documents: list[Document],
    similarity_threshold: float = 0.6,
    max_chunk_chars: int = 1000
) -> list[Document]:

    sections = split_sections(documents)

    chunks = chunk_documents(
        sections,
        similarity_threshold=similarity_threshold,
        max_chunk_chars=max_chunk_chars
    )

    # Adjust to the origin start index
    for chunk in chunks:

        chunk.metadata["start_index"] += (
            chunk.metadata["section_start_index"]
        )

    return chunks