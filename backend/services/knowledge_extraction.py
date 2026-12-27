import re

from pydantic import ValidationError

from backend.db.models import Ticket
from backend.services.knowledge_service import (
    contains_sensitive_info,
    prepare_knowledge_source,
    redact_pii,
)
from genai.llm.factory import get_llm_provider
from genai.llm.schemas import KnowledgeExtraction
from genai.prompts.knowledge import KNOWLEDGE_SYSTEM_PROMPT, build_knowledge_prompt

PLACEHOLDER = re.compile(
    r"REDACTED|<\s*user[ _-]?name\s*>|\byourusername\b|%username%",
    re.IGNORECASE,
)


def unsafe_output(text: str) -> bool:
    """Detect sensitive information and remaining placeholders."""

    return (
        contains_sensitive_info(text)
        or redact_pii(text) != text
        or PLACEHOLDER.search(text) is not None
    )


def extract_knowledge(ticket: Ticket) -> KnowledgeExtraction | None:
    """Extract reusable knowledge with one validation retry."""

    source = prepare_knowledge_source(ticket)

    if source is None:
        return None

    provider = get_llm_provider()

    prompt = build_knowledge_prompt(
        question=source.question,
        resolution=source.resolution,
    )

    retry_prompt = KNOWLEDGE_SYSTEM_PROMPT + (
        "\nRemove all personal paths, placeholders, emails and addresses. "
        "Do not reconstruct missing details. If essential steps depend on "
        "removed information, reject the entry."
    )

    for system_prompt in (KNOWLEDGE_SYSTEM_PROMPT, retry_prompt):

        raw = provider.generate(
            prompt=prompt,
            system_prompt=system_prompt,
            response_format=KnowledgeExtraction.model_json_schema(),
        )

        try:
            result = KnowledgeExtraction.model_validate_json(raw)

        except ValidationError as exc:
            errors = exc.errors(include_input=False)

            if len(errors) == 1 and errors[0]["type"] == "rejected_with_content":
                return None

            raise

        if not result.reusable:
            return None

        if not unsafe_output(result.question) and not unsafe_output(result.solution):
            return result

    return None