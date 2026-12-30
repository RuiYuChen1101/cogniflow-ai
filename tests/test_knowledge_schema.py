import json

import pytest
from pydantic import ValidationError

from genai.llm.schemas import KnowledgeExtraction


def test_reusable_knowledge():
    result = KnowledgeExtraction.model_validate_json(
        '{"reusable":true,"question":" Check battery health? ",'
        '"solution":" Run powercfg /batteryreport. "}'
    )

    assert result.reusable is True
    assert result.question == "Check battery health?"
    assert result.solution == "Run powercfg /batteryreport."


def test_rejected_knowledge():
    result = KnowledgeExtraction.model_validate_json(
        '{"reusable":false,"question":"","solution":""}'
    )

    assert result.reusable is False


@pytest.mark.parametrize(
    "changes",
    [
        {"question": "   "},
        {"solution": ""},
        {"solution": None},
        {"reusable": "true"},
        {"reusable": 1},
        {"reusable": False, "question": ""},
        {"reusable": False, "solution": ""},
        {"email": "user@example.com"},
        {"question": "a" * 2001},
        {"solution": "a" * 5001},
    ],
)
def test_invalid_knowledge(changes):
    data = {
        "reusable": True,
        "question": "How can I check battery health?",
        "solution": "Run powercfg /batteryreport.",
        **changes,
    }

    with pytest.raises(ValidationError):
        KnowledgeExtraction.model_validate_json(json.dumps(data))