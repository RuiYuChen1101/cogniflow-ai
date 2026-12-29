import pytest

from backend.db.models import Ticket
from backend.services.knowledge_preparation import (
    contains_sensitive_info,
    prepare_knowledge_source,
)


def test_prepare_knowledge_source():
    ticket = Ticket(
        status="closed",
        feedback_solved=True,
        question=" How can I check battery health? ",
        resolution=" Run powercfg /batteryreport. ",
        requester_email="user@example.com",
    )

    source = prepare_knowledge_source(ticket)

    assert source is not None

    assert vars(source) == {
        "question": "How can I check battery health?",
        "resolution": "Run powercfg /batteryreport.",
    }


@pytest.mark.parametrize(
    "status, solved, resolution",
    [
        ("closed", False, "Restart the computer."),
        ("closed", None, "Restart the computer."),
        ("open", True, "Restart the computer."),
        ("in_progress", True, "Restart the computer."),
        ("resolved", True, "Restart the computer."),
        ("closed", True, None),
        ("closed", True, ""),
        ("closed", True, "   "),
    ],
)
def test_skip_ineligible_ticket(status, solved, resolution):
    ticket = Ticket(
        status=status,
        feedback_solved=solved,
        question="Why is my laptop overheating?",
        resolution=resolution,
    )

    assert prepare_knowledge_source(ticket) is None


@pytest.mark.parametrize(
    "text",
    [
        "Password: example-only",
        "PASSWORD=example-only",
        "My password is example-only",
        "API_KEY=example-only",
        "api-key: example-only",
        "secret=example-only",
        "access_token=example-only",
        "refresh_token=example-only",
        "feedback_token=example-only",
        "Authorization: Bearer example-only",
        "-----BEGIN PRIVATE KEY-----",
        "-----BEGIN RSA PRIVATE KEY-----",
    ],
)
def test_detect_sensitive_credentials(text):
    assert contains_sensitive_info(text) is True


@pytest.mark.parametrize(
    "text",
    [
        "Run ipconfig /flushdns.",
        "Restart the computer.",
        "Run powercfg /batteryreport.",
        "How can I reset my password?",
        "How do I generate an API key?",
        "Contact user@example.com.",
        r"Open C:\Users\David\report.html",
    ],
)
def test_allow_non_credential_text(text):
    assert contains_sensitive_info(text) is False


@pytest.mark.parametrize("field", ["question", "resolution"])
def test_skip_ticket_with_credentials(field):
    ticket = Ticket(
        status="closed",
        feedback_solved=True,
        question="How can I check battery health?",
        resolution="Run powercfg /batteryreport.",
    )

    setattr(ticket, field, "Password: example-only")

    assert prepare_knowledge_source(ticket) is None