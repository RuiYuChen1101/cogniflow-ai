from uuid import uuid4

import pytest
from pydantic import TypeAdapter, ValidationError

from genai.retrieval.models import RetrievedChunk, RetrievedKnowledge, RetrievedSource


@pytest.fixture
def payload():
    key = str(uuid4())

    return {
        "point_id": key,
        "knowledge_id": key,
        "source_ticket_id": str(uuid4()),
        "question": "How do I reconnect a network drive?",
        "solution": "Enable Reconnect at sign-in.",
        "department": "IT",
        "score": 0.91,
    }


def test_mixed_sources(payload):

    document = {
        "point_id": str(uuid4()),
        "document_id": str(uuid4()),
        "filename": "guide.pdf",
        "department": "IT",
        "chunk_index": 0,
        "start_index": 0,
        "text": "Network drive setup",
        "score": 0.85,
    }

    adapter = TypeAdapter(list[RetrievedSource])

    sources = adapter.validate_python([document, payload])

    assert isinstance(sources[0], 	RetrievedChunk)
    assert isinstance(sources[1], RetrievedKnowledge)
    assert sources[1].solution == payload["solution"]

    assert adapter.validate_json(adapter.dump_json(sources)) == sources


def test_mismatched_id(payload):

    payload["point_id"] = str(uuid4())

    with pytest.raises(ValidationError, match="Point ID"):
        RetrievedKnowledge(**payload)


@pytest.mark.parametrize("field", ["question", "solution"])
def test_empty_content(payload, field):

    payload[field] = "   "

    with pytest.raises(ValidationError, match="cannot be empty"):
        RetrievedKnowledge(**payload)