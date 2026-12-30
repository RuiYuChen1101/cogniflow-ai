import pytest
from qdrant_client import QdrantClient
from qdrant_client.models import PointStruct

from backend.core.config import settings
from genai.embeddings.knowledge import VECTOR_SIZE, KnowledgeVectors
from genai.vectorstore.duplicates import find_duplicate_candidate
from genai.vectorstore.knowledge import COLLECTION, ensure_knowledge_collection

A = [1.0, 0.0] + [0.0] * (VECTOR_SIZE - 2)

B = [0.0, 1.0] + [0.0] * (VECTOR_SIZE - 2)

C = [0.96, 0.28] + [0.0] * (VECTOR_SIZE - 2)

QUERY = KnowledgeVectors(
    question=A,
    solution=B,
)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(
        settings,
        "knowledge_question_threshold",
        0.80,
    )

    monkeypatch.setattr(
        settings,
        "knowledge_solution_threshold",
        0.90,
    )

    db = QdrantClient(":memory:")

    try:
        ensure_knowledge_collection(db)
        yield db
    finally:
        db.close()


def add(client, point_id, question, solution):
    point = PointStruct(
        id=point_id,
        vector={
            "question": question,
            "solution": solution,
        },
    )

    client.upsert(
        collection_name=COLLECTION,
        points=[point],
    )


def test_empty(client):
    assert find_duplicate_candidate(client, QUERY) is None


def test_same_point(client):
    add(client, 1, A, B)

    match = find_duplicate_candidate(client, QUERY)

    assert match is not None
    assert match.point_id == 1
    assert match.question_score == pytest.approx(1.0)
    assert match.solution_score == pytest.approx(1.0)


def test_different_points(client):
    add(client, 1, A, A)
    add(client, 2, B, B)

    assert find_duplicate_candidate(client, QUERY) is None


def test_second_page(client):
    add(client, 1, A, A)
    add(client, 2, C, B)

    match = find_duplicate_candidate(
        client,
        QUERY,
        page_size=1,
    )

    assert match is not None
    assert match.point_id == 2
    assert match.question_score == pytest.approx(0.96)


@pytest.mark.parametrize(
    "stored, incoming, expected",
    [
        ("IT", "IT", True),
        ("IT", "HR", False),
        ("HR", "IT", False),
        ("HR", "HR", True),
        ("IT", None, False),
        (None, "IT", False),
        (None, None, True),
    ],
)
def test_duplicate_department(client, stored, incoming, expected):

    add(client, 1, A, B)

    client.set_payload(
        collection_name=COLLECTION,
        payload={"department": stored},
        points=[1],
    )

    match = find_duplicate_candidate(
        client,
        QUERY,
        department=incoming,
    )

    assert (match is not None) is expected