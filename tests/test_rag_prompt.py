from genai.prompts.rag import build_context, build_rag_prompt


def test_source_numbers_and_page_numbers(chunks):

    context = build_context(chunks)

    first, second = context.split("[2]")

    assert "[1]" in first

    assert "Page: 1" in first

    assert "Page: 2" in second

    for part, chunk in zip(
        [first, second],
        chunks,
        strict=True
    ):

        assert chunk.filename in part

        assert chunk.text in part

        assert chunk.section in part


def test_missing_metadata(chunks):

    chunk = chunks[0].model_copy(
        update={
            "page": None,
            "section": None
        }
    )

    context = build_context([chunk])

    assert "Page: N/A" in context

    assert "Section: N/A" in context


def test_question_and_context(chunks):

    question = "What does {VPN} mean?"

    prompt = build_rag_prompt(
        question,
        chunks
    )

    assert question in prompt

    assert build_context(chunks) in prompt