from dataclasses import dataclass
from math import isfinite

from genai.embeddings.ollama import embed_texts
from genai.llm.schemas import KnowledgeExtraction

VECTOR_SIZE = 768


@dataclass(frozen=True)
class KnowledgeVectors:
    question: list[float]
    solution: list[float]


def embed_knowledge(entry: KnowledgeExtraction) -> KnowledgeVectors:
    # Generate embeddings for reusable knowledge

    if not entry.reusable:
        raise ValueError("Cannot embed rejected knowledge")

    vectors = embed_texts(
        [entry.question, entry.solution],
        task="search_document",
    )

    if len(vectors) != 2:
        raise ValueError("Expected two embeddings")

    for name, vector in zip(("question", "solution"), vectors, strict=True):

        if len(vector) != VECTOR_SIZE:
            raise ValueError(f"Invalid {name} vector size")

        if not all(isfinite(x) for x in vector) or not any(vector):
            raise ValueError(f"Invalid {name} vector values")

    return KnowledgeVectors(
        question=vectors[0],
        solution=vectors[1],
    )