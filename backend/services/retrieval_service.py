from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import Document, KnowledgeEntry
from genai.retrieval.models import RetrievedSource
from genai.retrieval.retriever import retrieve_sources


def _indexed_ids(
    db: Session,
    model: type[Document] | type[KnowledgeEntry],
    department: str | None,
) -> list[UUID]:

    statement = select(model.id).where(
        model.status == "indexed"
    )

    if department is not None:

        statement = statement.where(
            model.department == department
        )

    return list(
        db.scalars(statement).all()
    )


# retriever.py for embedding and search in Qdrant
def retrieve_indexed_sources(
    db: Session,
    question: str,
    department: str | None = None,
    top_k: int = 5,
) -> list[RetrievedSource]:

    if department is not None:
        department = department.strip()

    return retrieve_sources(
        question=question,
        department=department,
        top_k=top_k,
        document_ids=_indexed_ids(db, Document, department),
        knowledge_ids=_indexed_ids(db, KnowledgeEntry, department),
    )