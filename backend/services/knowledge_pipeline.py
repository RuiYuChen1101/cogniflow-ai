import logging
from uuid import UUID

from qdrant_client import QdrantClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import KnowledgeEntry, Ticket
from backend.services.knowledge_extraction import extract_knowledge
from backend.services.knowledge_indexing import index_knowledge
from backend.services.knowledge_persistence import save_knowledge
from genai.embeddings.knowledge import embed_knowledge
from genai.vectorstore.duplicates import find_duplicate_candidate
from genai.vectorstore.knowledge import ensure_knowledge_collection

logger = logging.getLogger(__name__)


def process_ticket_knowledge(
    db: Session,
    client: QdrantClient,
    ticket_id: UUID,
) -> UUID | None:

    # Retrieve the source ticket
    with db.begin():

        ticket = db.get(Ticket, ticket_id)

        if ticket is None:
            return None

        db.expunge(ticket)

        existing = db.scalar(
            select(KnowledgeEntry).where(
                KnowledgeEntry.source_ticket_id == ticket_id
            )
        )

        if existing is not None:

            knowledge_id = existing.id

            if existing.status == "indexed":
                return knowledge_id

    # Processed Case but failed Indexing
    if existing is not None:

        with db.begin():
            index_knowledge(db, client, knowledge_id)

        return knowledge_id

    # Knowledge event not process yet
    entry = extract_knowledge(ticket)

    if entry is None:
        logger.info(
            "Knowledge extraction skipped for ticket %s",
            ticket_id,
        )
        return None

    vectors = embed_knowledge(entry)
    ensure_knowledge_collection(client)
    duplicate = find_duplicate_candidate(
        client,
        vectors,
        department=ticket.department,
    )

    if duplicate is not None:
        logger.info(
            "Duplicate knowledge found for ticket %s: %s",
            ticket_id,
            duplicate.point_id,
        )
        return None

    # Save to PostgreSQL
    with db.begin():

        knowledge_id = save_knowledge(db, ticket_id, entry)

        if knowledge_id is None:
            return None

    # Save to Qdrant
    with db.begin():

        saved = db.get(KnowledgeEntry, knowledge_id)

        if saved is None:
            raise RuntimeError('Persisted knowledge entry not found')

        # Reuse embeddings only when the persisted content matches
        reusable_vectors = (
            vectors
            if saved.question == entry.question and saved.solution == entry.solution
            else None
        )

        indexed = index_knowledge(
            db,
            client,
            knowledge_id,
            vectors=reusable_vectors,
        )

    if not indexed:
        logger.warning(
            "Knowledge %s saved but indexing failed",
            knowledge_id,
        )

    return knowledge_id