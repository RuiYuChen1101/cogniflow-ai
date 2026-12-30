from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from genai.retrieval import retriever


@pytest.fixture
def services(monkeypatch):

    embed = Mock(return_value=[[0.1, 0.2]])

    client = Mock()

    search = Mock()

    monkeypatch.setattr(
        retriever,
        "embed_texts",
        embed
    )

    monkeypatch.setattr(
        retriever,
        "get_qdrant_client",
        lambda: client
    )

    monkeypatch.setattr(
        retriever,
        "search_chunks",
        search
    )

    return embed, client, search


def test_query_embedding_and_mapping(chunks, services):

    embed, client, search = services

    chunk = chunks[0]

    payload = chunk.model_dump(
        mode="json",
        exclude={"point_id", "score"}
    )

    search.return_value = [
        SimpleNamespace(
            id=chunk.point_id,
            score=chunk.score,
            payload=payload
        )
    ]

    ids = [chunk.document_id]

    result = retriever.retrieve_sources(
        " VPN? ",
        department="IT",
        top_k=2,
        document_ids=ids,
        knowledge_ids=[],
    )

    embed.assert_called_once_with(
        ["VPN?"],
        task="search_query"
    )

    search.assert_called_once_with(
        client,
        [0.1, 0.2],
        limit=2,
        department="IT",
        document_ids=ids
    )

    assert result == [chunk]

    client.close.assert_called_once()


@pytest.mark.parametrize(
    "question,k",
    [
        ("  ", 1),
        ("VPN?", 0),
        ("VPN?", -1)
    ]
)
def test_bad_query(services, question, k):

    with pytest.raises(ValueError):

        retriever.retrieve_sources(
            question,
            document_ids=None,
            knowledge_ids=[],
            top_k=k
        )

    services[0].assert_not_called()


def test_empty_allowed_ids(services):

    result = retriever.retrieve_sources(
        "VPN?",
        document_ids=[],
        knowledge_ids=[]
    )

    assert result == []

    services[0].assert_not_called()

    services[2].assert_not_called()


def test_search_failure_closes_client(services):

    _, client, search = services

    search.side_effect = RuntimeError("offline")

    with pytest.raises(RuntimeError, match="offline"):

        retriever.retrieve_sources(
            "VPN?",
            document_ids=None,
            knowledge_ids=[]
        )

    client.close.assert_called_once()


def test_missing_payload(services):

    _, client, search = services

    search.return_value = [
        SimpleNamespace(payload=None)
    ]

    with pytest.raises(ValueError, match="payload"):

        retriever.retrieve_sources(
            "VPN?",
            document_ids=None,
            knowledge_ids=[]
        )

    client.close.assert_called_once()