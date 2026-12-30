from unittest.mock import patch
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.db.models import Document, KnowledgeEntry, Ticket
from backend.services.retrieval_service import retrieve_indexed_sources


@pytest.mark.parametrize(
    "department,expected",
    [
        (" IT ", {0}),
        ("HR", {1}),
        (None, {0, 1}),
        ("Sales", set())
    ]
)
def test_indexed_documents_only(department, expected):

    engine = create_engine("sqlite://")

    Document.__table__.create(engine)
    Ticket.__table__.create(engine)
    KnowledgeEntry.__table__.create(engine)

    ids = [uuid4() for _ in range(6)]

    rows = [
        ("IT", "indexed"),
        ("HR", "indexed"),
        ("IT", "pending"),
        ("IT", "processing"),
        ("IT", "failed"),
        ("IT", "deleting")
    ]

    with Session(engine) as db:

        for i, (dept, status) in enumerate(rows):

            document = Document(
                id=ids[i],
                filename=f"{i}.pdf",
                department=dept,
                status=status,
                file_hash=f"{i:064x}"
            )

            db.add(document)

        db.flush()

        with patch(
            "backend.services.retrieval_service.retrieve_sources",
            return_value=[]
        ) as retrieve:

            result = retrieve_indexed_sources(
                db,
                "VPN?",
                department=department,
                top_k=2
            )

            assert result == []

            retrieve.assert_called_once()

            args = retrieve.call_args.kwargs

            assert set(args["document_ids"]) == {
                ids[i] for i in expected
            }

            assert args["department"] == (
                department.strip() if department else None
            )

            assert args["question"] == "VPN?"

            assert args["top_k"] == 2

    engine.dispose()