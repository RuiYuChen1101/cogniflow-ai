from unittest.mock import Mock
from uuid import uuid4

import pytest
from qdrant_client import QdrantClient
from qdrant_client.models import PointStruct
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.core.config import settings
from backend.db.models import Document, KnowledgeEntry, Ticket
from backend.services.retrieval_service import retrieve_indexed_sources
from genai.embeddings.knowledge import KnowledgeVectors
from genai.retrieval import retriever
from genai.vectorstore.knowledge import ensure_knowledge_collection, upsert_knowledge
from genai.vectorstore.qdrant import ensure_collection


@pytest.mark.parametrize("pdf, k, expected", [
    (True, 2, ["ticket", "pdf"]),
    (True, 1, ["ticket"]),
    (False, 3, ["ticket"]),
])
def test_dual_search(chunks, monkeypatch, pdf, k, expected):

    engine = create_engine("sqlite://")

    for model in (Document, Ticket, KnowledgeEntry):
        model.__table__.create(engine)

    client = QdrantClient(":memory:")

    ensure_collection(client)
    ensure_knowledge_collection(client)

    # Simulate query embeddings
    query = [1.0, 0.0] + [0.0] * 766
    other = [0.8, 0.6] + [0.0] * 766

    embed = Mock(return_value=[query])

    monkeypatch.setattr(retriever, "embed_texts", embed)
    monkeypatch.setattr(retriever, "get_qdrant_client", lambda: client)

    # Insert document chunk
    chunk = chunks[0]

    client.upsert(
        settings.qdrant_collection,
        [
            PointStruct(
                id=chunk.point_id,
                vector=other,
                payload=chunk.model_dump(
                    mode="json",
                    exclude={"score", "point_id"},
                ),
            )
        ],
    )

    with Session(engine) as db:

        db.add(
            Document(
                id=chunk.document_id,
                filename=chunk.filename,
                department="IT",
                file_hash="a" * 64,
                status="indexed" if pdf else "pending",
            )
        )

        # Insert ticket knowledge
        for dept, status in [
            ("IT", "indexed"),
            ("IT", "failed"),
            ("HR", "indexed"),
        ]:

            key, ticket = uuid4(), uuid4()

            db.add(
                Ticket(
                    id=ticket,
                    thread_id=uuid4(),
                    question="VPN?",
                )
            )

            db.flush()

            db.add(
                KnowledgeEntry(
                    id=key,
                    source_ticket_id=ticket,
                    department=dept,
                    question="VPN?",
                    solution="Reconnect",
                    status=status,
                )
            )

            upsert_knowledge(
                client,
                knowledge_id=key,
                source_ticket_id=ticket,
                question="VPN?",
                solution="Reconnect",
                department=dept,
                vectors=KnowledgeVectors(
                    question=query,
                    solution=other,
                ),
            )

        db.flush()

        result = retrieve_indexed_sources(
            db,
            " VPN? ",
            department=" IT ",
            top_k=k,
        )

    # Verify a single embedding call
    embed.assert_called_once_with(
        ["VPN?"],
        task="search_query",
    )

    # Verify ranking and department filtering
    assert [
        "ticket" if hasattr(s, "knowledge_id") else "pdf"
        for s in result
    ] == expected

    assert all(s.department == "IT" for s in result)

    engine.dispose()