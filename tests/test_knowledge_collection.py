import pytest
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams

from genai.vectorstore.knowledge import COLLECTION, ensure_knowledge_collection


@pytest.fixture
def client():
    db = QdrantClient(":memory:")

    try:
        yield db
    finally:
        db.close()


def test_create_and_reuse(client):
    ensure_knowledge_collection(client)
    ensure_knowledge_collection(client)

    vectors = client.get_collection(COLLECTION).config.params.vectors

    assert set(vectors) == {"question", "solution"}

    assert all(
        v.size == 768 and v.distance == Distance.COSINE
        for v in vectors.values()
    )


@pytest.mark.parametrize(
    "size, distance",
    [
        (384, Distance.COSINE),
        (768, Distance.DOT),
    ],
)
def test_incompatible_vector(client, size, distance):
    client.create_collection(
        collection_name=COLLECTION,
        vectors_config={
            "question": VectorParams(
                size=768,
                distance=Distance.COSINE,
            ),
            "solution": VectorParams(
                size=size,
                distance=distance,
            ),
        },
    )

    with pytest.raises(ValueError, match="solution"):
        ensure_knowledge_collection(client)


def test_unnamed_vector(client):
    client.create_collection(
        collection_name=COLLECTION,
        vectors_config=VectorParams(
            size=768,
            distance=Distance.COSINE,
        ),
    )

    with pytest.raises(ValueError, match="question and solution"):
        ensure_knowledge_collection(client)