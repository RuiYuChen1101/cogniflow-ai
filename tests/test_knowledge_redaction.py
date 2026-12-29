import json
from unittest.mock import patch

import pytest

from backend.db.models import Ticket
from backend.services.knowledge_extraction import extract_knowledge
from backend.services.knowledge_preparation import redact_pii


@pytest.mark.parametrize(
    "text, expected",
    [
        (
            r"C:\Users\David Smith\battery-report.html",
            "[REDACTED_PATH]",
        ),
        (
            "/home/alice/report.txt",
            "[REDACTED_PATH]",
        ),
        (
            "/Users/alice/report.txt",
            "[REDACTED_PATH]",
        ),
        (
            "user+it@example.com",
            "[REDACTED_EMAIL]",
        ),
        (
            "192.168.1.20:443",
            "[REDACTED_IP]:443",
        ),
        (
            "2001:db8::1",
            "[REDACTED_IP]",
        ),
        (
            "Run ipconfig /flushdns.",
            "Run ipconfig /flushdns.",
        ),
    ],
)
def test_redact_pii(text, expected):
    assert redact_pii(text) == expected


@patch("backend.services.knowledge_extraction.get_llm_provider")
def test_model_input(factory):
    ticket = Ticket(
        status="closed",
        feedback_solved=True,
        question="Contact david@example.com about 192.168.1.20",
        resolution=r"Run powercfg /batteryreport. Open C:\Users\David\report.html",
    )

    generate = factory.return_value.generate

    generate.return_value = (
        '{"reusable":false,"question":"","solution":""}'
    )

    extract_knowledge(ticket)

    assert json.loads(generate.call_args.kwargs["prompt"]) == {
        "question": "Contact [REDACTED_EMAIL] about [REDACTED_IP]",
        "resolution": "Run powercfg /batteryreport. Open [REDACTED_PATH]",
    }

    assert "David" in ticket.resolution


@patch("backend.services.knowledge_extraction.get_llm_provider")
def test_credentials_checked_before_redaction(factory):
    ticket = Ticket(
        status="closed",
        feedback_solved=True,
        question="How can I open the report?",
        resolution=r"Open C:\Users\David\report.html Password: demo",
    )

    assert extract_knowledge(ticket) is None

    factory.assert_not_called()