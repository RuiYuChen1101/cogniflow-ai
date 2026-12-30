import pytest
from qdrant_client import QdrantClient
from qdrant_client.models import PointStruct
from sklearn.metrics.pairwise import cosine_similarity

from genai.embeddings.knowledge import embed_knowledge
from genai.llm.schemas import KnowledgeExtraction
from genai.vectorstore.duplicates import find_duplicate_candidate
from genai.vectorstore.knowledge import (
    COLLECTION,
    ensure_knowledge_collection,
)

BATTERY = (
    "How can I check battery health on Windows?",
    "Run powercfg /batteryreport and open the generated HTML report.",
)

IP = "How can I check my IP address on Windows?"

CASES = [
    (
        "Identical",
        BATTERY,
        BATTERY,
        True,
    ),
    (
        "Same meaning",
        BATTERY,
        (
            "How do I generate a Windows laptop battery report?",
            "Execute powercfg /batteryreport and view the HTML file.",
        ),
        True,
    ),
    (
        "Same question",
        (
            IP,
            "Run ipconfig and find the IPv4 address.",
        ),
        (
            IP,
            "Open Network settings and view the IPv4 address.",
        ),
        False,
    ),
    (
        "Different topic",
        BATTERY,
        (
            "How do I check my Python version on Windows?",
            "Run python --version in Command Prompt.",
        ),
        False,
    ),
    (
        "Similar command",
        BATTERY,
        (
            "How do I generate a Windows energy report?",
            "Run powercfg /energy and open the generated HTML report.",
        ),
        False,
    ),
]


def encode(pair):
    return embed_knowledge(
        KnowledgeExtraction(
            reusable=True,
            question=pair[0],
            solution=pair[1],
        )
    )


@pytest.mark.parametrize(
    "name, base, candidate, expected",
    CASES,
)
def test_duplicate_search(name, base, candidate, expected):
    stored = encode(base)
    query = encode(candidate)

    client = QdrantClient(":memory:")

    try:
        ensure_knowledge_collection(client)

        point = PointStruct(
            id=1,
            vector={
                "question": stored.question,
                "solution": stored.solution,
            },
        )

        client.upsert(
            collection_name=COLLECTION,
            points=[point],
        )

        match = find_duplicate_candidate(client, query)

    finally:
        client.close()

    q = cosine_similarity(
        [stored.question],
        [query.question],
    )[0, 0]

    s = cosine_similarity(
        [stored.solution],
        [query.solution],
    )[0, 0]

    found = match is not None

    print(
        f"{name}: "
        f"Q={q:.4f} "
        f"S={s:.4f} "
        f"match={found}"
    )

    assert found == expected