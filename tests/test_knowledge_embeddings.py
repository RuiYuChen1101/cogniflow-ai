from unittest.mock import patch

import pytest

from genai.embeddings.knowledge import embed_knowledge
from genai.llm.schemas import KnowledgeExtraction


@pytest.fixture
def entry():
    return KnowledgeExtraction(
        reusable=True,
        question="How can I check battery health on Windows?",
        solution="Run powercfg /batteryreport.",
    )


@pytest.fixture
def embed():
    with patch("genai.embeddings.knowledge.embed_texts") as mock:
        yield mock


def test_embedding_order(entry, embed):
    question = [1.0] + [0.0] * 767
    solution = [0.0] * 767 + [1.0]

    embed.return_value = [question, solution]

    result = embed_knowledge(entry)

    embed.assert_called_once_with(
        [entry.question, entry.solution],
        task="search_document",
    )

    assert result.question == question
    assert result.solution == solution


def test_rejected_entry(embed):
    entry = KnowledgeExtraction(
        reusable=False,
        question="",
        solution="",
    )

    with pytest.raises(ValueError, match="rejected"):
        embed_knowledge(entry)

    embed.assert_not_called()


@pytest.mark.parametrize(
    "vectors",
    [
        [[1.0] * 768],
        [[1.0] * 767, [1.0] * 768],
        [[1.0] * 768, [1.0] * 769],
        [[0.0] * 768, [1.0] * 768],
        [[1.0] * 768, [float("nan")] * 768],
        [[float("inf")] * 768, [1.0] * 768],
    ],
)
def test_invalid_embeddings(entry, embed, vectors):
    embed.return_value = vectors

    with pytest.raises(ValueError, match="Expected two|Invalid"):
        embed_knowledge(entry)