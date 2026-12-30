from dataclasses import dataclass

from qdrant_client import QdrantClient
from qdrant_client.models import (
    FieldCondition,
    Filter,
    IsEmptyCondition,
    MatchValue,
    PayloadField,
    SearchParams,
)
from sklearn.metrics.pairwise import cosine_similarity

from backend.core.config import settings
from genai.embeddings.knowledge import KnowledgeVectors
from genai.vectorstore.knowledge import COLLECTION


@dataclass(frozen=True)
class DuplicateCandidate:
    point_id: str | int
    question_score: float
    solution_score: float


def find_duplicate_candidate(
    client: QdrantClient,
    vectors: KnowledgeVectors,
    *,
    department: str | None = None,
    page_size: int = 32,
) -> DuplicateCandidate | None:
    # Find an existing knowledge entry matching both vectors.

    if page_size < 1:
        raise ValueError("page_size must be positive")

    if department is None:
        condition = IsEmptyCondition(
            is_empty=PayloadField(key="department")
        )
    else:
        condition = FieldCondition(
            key="department",
            match=MatchValue(value=department),
        )

    query_filter = Filter(must=[condition])
    offset = 0

    while True:

        # Search Semantic Question
        points = client.query_points(
            collection_name=COLLECTION,
            query=vectors.question,
            using="question",
            query_filter=query_filter,
            search_params=SearchParams(exact=True),
            score_threshold=settings.knowledge_question_threshold,
            with_vectors=["solution"],
            with_payload=False,
            limit=page_size,
            offset=offset,
        ).points

        for point in points:

            if not isinstance(point.vector, dict) or "solution" not in point.vector:
                raise ValueError(
                    f"Missing solution vector for point {point.id}"
                )

            # Search Semantic Solution
            score = float(
                cosine_similarity(
                    [vectors.solution],
                    [point.vector["solution"]],
                )[0, 0]
            )

            # Return Similar Question and Solution
            if score >= settings.knowledge_solution_threshold:
                return DuplicateCandidate(
                    point_id=point.id,
                    question_score=point.score,
                    solution_score=score,
                )

        if len(points) < page_size:
            return None

        offset += len(points)