from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import Document
from genai.retrieval.models import RetrievedChunk
from genai.retrieval.retriever import retrieve_chunks


def retrieve_indexed_chunks(
    db: Session,
    question: str,
    department: str | None = None,
    top_k: int = 5
) -> list[RetrievedChunk]:

    statement = select(Document.id).where(
        Document.status == "indexed"
    )

    if department is not None:

        department = department.strip()

        statement = statement.where(
            Document.department == department
        )

    document_ids = list(
        db.scalars(statement).all()
    )

    # Retriever.py for Embedding and Search in Qdrant
    return retrieve_chunks(
        question=question,
        department=department,
        top_k=top_k,
        document_ids=document_ids
    )