import logging
from uuid import UUID

import httpx
from qdrant_client import QdrantClient
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse
from sqlalchemy import update
from sqlalchemy.orm import Session

from backend.db.models import KnowledgeEntry
from genai.embeddings.knowledge import KnowledgeVectors, embed_knowledge
from genai.llm.schemas import KnowledgeExtraction
from genai.vectorstore.knowledge import (
    ensure_knowledge_collection,
    upsert_knowledge,
)

logger = logging.getLogger(__name__)


def index_knowledge(
    db: Session,
    client: QdrantClient,
    knowledge_id: UUID,
    *,
    vectors: KnowledgeVectors | None = None,
) -> bool:

    #Index a persisted knowledge entry in Qdrant
    knowledge = db.get(KnowledgeEntry, knowledge_id)

    if knowledge is None:
        return False

    if knowledge.status == "indexed":
        return True

    try:
        # Reconstruct the structured knowledge
        entry = KnowledgeExtraction(
            reusable=True,
            question=knowledge.question,
            solution=knowledge.solution,
        )

        if vectors is None:
            vectors = embed_knowledge(entry)
        ensure_knowledge_collection(client)

        upsert_knowledge(
            client,
            knowledge_id=knowledge.id,
            source_ticket_id=knowledge.source_ticket_id,
            question=knowledge.question,
            solution=knowledge.solution,
            department=knowledge.department,
            vectors=vectors,
        )

    except (
        httpx.HTTPError,
        ResponseHandlingException,
        UnexpectedResponse,
        ValueError,
        RuntimeError,
    ) as exc:
        # Preserve successful indexing by concurrent workers
        db.execute(
            update(KnowledgeEntry)
            .where(
                KnowledgeEntry.id == knowledge_id,
                KnowledgeEntry.status != "indexed",
            )
            .values(status="failed")
        )

        logger.error(
            "Knowledge indexing failed: %s (%s)",
            knowledge_id,
            type(exc).__name__,
        )

        return False

    # Mark knowledge as successfully indexed
    knowledge.status = "indexed"
    db.flush()

    logger.info(
        "Knowledge indexed successfully: %s",
        knowledge_id,
    )

    return True

