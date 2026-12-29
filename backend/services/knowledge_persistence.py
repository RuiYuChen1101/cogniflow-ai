from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.db.models import KnowledgeEntry, Ticket
from backend.services.knowledge_extraction import unsafe_output
from backend.services.knowledge_preparation import prepare_knowledge_source
from genai.llm.schemas import KnowledgeExtraction


# Save knowledge to PostgreSQL
def save_knowledge(
    db: Session,
    ticket_id: UUID,
    entry: KnowledgeExtraction,
) -> UUID | None:

    if not entry.reusable:
        return None

    if unsafe_output(entry.question) or unsafe_output(entry.solution):
        return None

    ticket = db.get(
        Ticket,
        ticket_id,
        with_for_update=True,
    )

    if ticket is None or prepare_knowledge_source(ticket) is None:
        return None

    stmt = (
        insert(KnowledgeEntry)
        .values(
            source_ticket_id=ticket.id,
            question=entry.question,
            solution=entry.solution,
            department=ticket.department,
        )
        .on_conflict_do_nothing(
            index_elements=[KnowledgeEntry.source_ticket_id]
        )
        .returning(KnowledgeEntry.id)
    )

    knowledge_id = db.scalar(stmt)

    if knowledge_id is not None:
        return knowledge_id

    query = select(KnowledgeEntry.id).where(
        KnowledgeEntry.source_ticket_id == ticket.id
    )

    return db.execute(query).scalar_one()