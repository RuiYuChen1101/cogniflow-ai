import re
from dataclasses import dataclass
from ipaddress import ip_address

from backend.db.models import Ticket

SENSITIVE_PATTERNS = (
    r"\b(?:password|passwd|pwd|secret)\b\s*(?:[:=]|is\b)",
    r"\b(?:api[_ -]?key|token)\b\s*(?:[:=]|is\b)",
    r"(?:access|refresh|feedback|auth)[_ -]?token\s*[:=]",
    r"\bbearer\s+\S+",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
)

PATH = re.compile(
    r'(?:[a-z]:[\\/]+users[\\/]+|/(?:home|users)/|%userprofile%[\\/]|~/)'
    r'[^"\r\n]*',
    re.IGNORECASE,
)

EMAIL = re.compile(
    r"[\w.+%-]+@[\w.-]*\w"
)

IP = re.compile(
    r"(?<!\w)(?:\d{1,3}(?:\.\d{1,3}){3}|(?:[a-f\d]{0,4}:){2,8}[a-f\d]{0,4})(?!\w)",
    re.IGNORECASE,
)


# Detect potentially sensitive credentials
def contains_sensitive_info(text: str) -> bool:

    return any(
        re.search(pattern, text, re.IGNORECASE)
        for pattern in SENSITIVE_PATTERNS
    )


# Replace valid IP addresses with a redaction marker
def redact_ip(match: re.Match[str]) -> str:

    value = match.group()

    try:
        ip_address(value)

    except ValueError:
        return value

    return "[REDACTED_IP]"


# Remove identifiable information before LLM processing
def redact_pii(text: str) -> str:

    text = PATH.sub("[REDACTED_PATH]", text)
    text = EMAIL.sub("[REDACTED_EMAIL]", text)
    text = IP.sub(redact_ip, text)

    return text


@dataclass(frozen=True)
class KnowledgeSource:
    question: str
    resolution: str


# Prepare eligible tickets for knowledge extraction
def prepare_knowledge_source(ticket: Ticket) -> KnowledgeSource | None:

    if ticket.status != "closed":
        return None

    if ticket.feedback_solved is not True:
        return None

    question = ticket.question.strip()
    resolution = (ticket.resolution or "").strip()

    if not question or not resolution:
        return None

    if contains_sensitive_info(question):
        return None

    if contains_sensitive_info(resolution):
        return None

    return KnowledgeSource(
        question=redact_pii(question),
        resolution=redact_pii(resolution),
    )