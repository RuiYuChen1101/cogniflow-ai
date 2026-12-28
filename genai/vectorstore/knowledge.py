from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams

from genai.embeddings.knowledge import VECTOR_SIZE

COLLECTION = "ticket_knowledge"
VECTOR_NAMES = ("question", "solution")


def ensure_knowledge_collection(client: QdrantClient) -> None:
    """Create or validate the ticket knowledge collection."""

    if not client.collection_exists(COLLECTION):

        client.create_collection(
            collection_name=COLLECTION,
            vectors_config={
                name: VectorParams(
                    size=VECTOR_SIZE,
                    distance=Distance.COSINE,
                )
                for name in VECTOR_NAMES
            },
        )

    vectors = client.get_collection(COLLECTION).config.params.vectors

    if not isinstance(vectors, dict) or set(vectors) != set(VECTOR_NAMES):
        raise ValueError(
            f"{COLLECTION}: expected question and solution vectors"
        )

    for name, params in vectors.items():

        if params.size != VECTOR_SIZE or params.distance != Distance.COSINE:

            raise ValueError(
                f"{COLLECTION}.{name}: expected {VECTOR_SIZE} dimensions and Cosine"
            )