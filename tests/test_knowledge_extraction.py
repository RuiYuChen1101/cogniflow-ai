import json
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from backend.db.models import Ticket
from backend.services.knowledge_extraction import extract_knowledge
from genai.llm.schemas import KnowledgeExtraction
from genai.prompts.knowledge import KNOWLEDGE_SYSTEM_PROMPT


@pytest.fixture
def ticket():
    return Ticket(
        status="closed",
        feedback_solved=True,
        question="How can I check battery health on Windows?",
        resolution="Run powercfg /batteryreport.",
        requester_email="user@example.com",
    )


@pytest.fixture
def factory():
    with patch("backend.services.knowledge_extraction.get_llm_provider") as mock:
        yield mock


def test_extract_knowledge(ticket, factory):
    generate = factory.return_value.generate

    generate.return_value = json.dumps({
        "reusable": True,
        "question": ticket.question,
        "solution": ticket.resolution,
    })

    result = extract_knowledge(ticket)

    assert result is not None
    assert result.solution == ticket.resolution

    generate.assert_called_once()

    args = generate.call_args.kwargs

    assert json.loads(args["prompt"]) == {
        "question": ticket.question,
        "resolution": ticket.resolution,
    }

    assert args["system_prompt"] == KNOWLEDGE_SYSTEM_PROMPT
    assert args["response_format"] == KnowledgeExtraction.model_json_schema()


def test_negative_feedback_skips_model(ticket, factory):
    ticket.feedback_solved = False

    assert extract_knowledge(ticket) is None

    factory.assert_not_called()


@pytest.mark.parametrize(
    "raw",
    [
        '{"reusable":false,"question":"","solution":""}',
        '{"reusable":true,"question":"Help?","solution":"Password: demo"}',
    ],
)
def test_reject_result(ticket, factory, raw):
    factory.return_value.generate.return_value = raw

    assert extract_knowledge(ticket) is None


def test_invalid_response(ticket, factory):
    factory.return_value.generate.return_value = "invalid"

    with pytest.raises(ValidationError):
        extract_knowledge(ticket)


@pytest.mark.parametrize("field", ["question", "solution"])
@pytest.mark.parametrize(
    "value",
    [
        r"C:\Users\<username>\battery-report.html",
        r"C:\Users\David\battery-report.html",
        "[REDACTED_PATH]",
        "YourUsername",
        "user@example.com",
        "192.168.1.20",
    ],
)
def test_block_unsafe_output(ticket, factory, field, value):
    data = {
        "reusable": True,
        "question": ticket.question,
        "solution": ticket.resolution,
    }

    data[field] += " " + value

    factory.return_value.generate.return_value = json.dumps(data)

    assert extract_knowledge(ticket) is None
    assert factory.return_value.generate.call_count == 2


def test_retry_success(ticket, factory):
    generate = factory.return_value.generate

    generate.side_effect = [
        '{"reusable":true,"question":"Battery?","solution":"Contact leaked@example.com"}',
        '{"reusable":true,"question":"Battery?","solution":"Run powercfg /batteryreport."}',
    ]

    result = extract_knowledge(ticket)

    assert result is not None
    assert result.solution == ticket.resolution

    first, second = generate.call_args_list

    assert first.kwargs["prompt"] == second.kwargs["prompt"]

    assert first.kwargs["system_prompt"] != second.kwargs["system_prompt"]

    assert "leaked@example.com" not in str(second.kwargs)


@pytest.mark.parametrize(
    "raw",
    [
        '{"reusable":false,"question":"","solution":""}',
        '{"reusable":false,"question":"Help?","solution":""}',
        '{"reusable":false,"question":"","solution":"Fixed"}',
        '{"reusable":false,"question":"Help?","solution":"Fixed"}',
    ],
)
def test_no_retry_after_rejection(ticket, factory, raw):
    generate = factory.return_value.generate

    generate.return_value = raw

    assert extract_knowledge(ticket) is None

    generate.assert_called_once()