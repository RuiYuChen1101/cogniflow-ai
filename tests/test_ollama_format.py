from unittest.mock import patch

import pytest

from genai.llm.ollama import OllamaProvider
from genai.llm.schemas import RAGGeneration


@pytest.mark.parametrize(
    "structured",
    [True, False]
)
def test_format_only_when_requested(structured):

    provider = OllamaProvider()

    schema = RAGGeneration.model_json_schema()

    options = (
        {"response_format": schema}
        if structured
        else {}
    )

    content = (
        '{"answer":"Unknown","answerable":false,"citations":[]}'
        if structured
        else "Hi"
    )

    with patch(
        "genai.llm.ollama.httpx.post"
    ) as post:

        post.return_value.json.return_value = {
            "message": {
                "content": content
            }
        }

        result = provider.generate(
            prompt="Hello",
            system_prompt="Rules",
            **options
        )

        assert result == content

        payload = post.call_args.kwargs["json"]

        assert payload["messages"] == [
            {
                "role": "system",
                "content": "Rules"
            },
            {
                "role": "user",
                "content": "Hello"
            }
        ]

        if structured:

            assert payload["format"] == schema

        else:

            assert "format" not in payload

        post.return_value.raise_for_status.assert_called_once()