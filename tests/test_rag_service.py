import json
from unittest.mock import Mock, patch

import pytest
from pydantic import ValidationError

from backend.services.rag_service import generate_rag_answer, validate_citations
from genai.llm.schemas import RAGGeneration
from genai.prompts.templates import RAG_SYSTEM_PROMPT


def ask(chunks, provider):

    with patch(
        "backend.services.rag_service.retrieve_indexed_sources",
        return_value=chunks
    ):

        return generate_rag_answer(
            db=Mock(),
            provider=provider,
            question="How long?",
            department="IT"
        )


def test_answer_with_one_source(chunks):

    provider = Mock()

    provider.generate.return_value = (
        '{"answer":"30 seconds","answerable":true,"citations":[1]}'
    )

    result = ask(chunks, provider)

    assert result.answer == "30 seconds"

    assert result.answerable is True

    assert result.sources == [chunks[0]]

    provider.generate.assert_called_once()

    args = provider.generate.call_args.kwargs

    assert args["response_format"] == RAGGeneration.model_json_schema()

    assert args["system_prompt"] == RAG_SYSTEM_PROMPT

    assert "How long?" in args["prompt"]

    assert all(
        chunk.text in args["prompt"]
        for chunk in chunks
    )


def test_no_documents_skips_llm():

    provider = Mock()

    result = ask([], provider)

    assert result.answerable is False

    assert result.sources == []

    provider.generate.assert_not_called()


def test_insufficient_evidence(chunks):

    provider = Mock()

    provider.generate.return_value = (
        '{"answer":"Unknown","answerable":false,"citations":[]}'
    )

    result = ask(chunks, provider)

    assert result.answerable is False

    assert result.sources == []

    provider.generate.assert_called_once()


def test_first_occurrence_order(chunks):

    generation = RAGGeneration(
        answer="Both",
        answerable=True,
        citations=[2, 1, 2]
    )

    result = validate_citations(
        generation,
        chunks
    )

    assert result == [
        chunks[1],
        chunks[0]
    ]


@pytest.mark.parametrize(
    "answerable,refs",
    [
        (True, []),
        (True, [0]),
        (True, [-1]),
        (True, [1, 3]),
        (False, [1])
    ]
)
def test_bad_citations(chunks, answerable, refs):

    generation = RAGGeneration(
        answer="Example",
        answerable=answerable,
        citations=refs
    )

    with pytest.raises(ValueError):

        validate_citations(
            generation,
            chunks
        )


@pytest.mark.parametrize(
    "raw",
    [
        "invalid JSON",

        '{"answer":"missing fields"}',

        json.dumps({
            "answer": "",
            "answerable": True,
            "citations": [1]
        }),

        json.dumps({
            "answer": "OK",
            "answerable": "true",
            "citations": [1]
        }),

        json.dumps({
            "answer": "OK",
            "answerable": True,
            "citations": ["1"]
        }),

        json.dumps({
            "answer": "OK",
            "answerable": True,
            "citations": [1],
            "extra": 1
        })
    ]
)
def test_bad_llm_output(chunks, raw):

    provider = Mock()

    provider.generate.return_value = raw

    with pytest.raises(ValidationError):

        ask(chunks, provider)