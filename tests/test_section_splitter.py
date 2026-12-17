from langchain_core.documents import Document

from genai.ingestion.section_splitter import split_sections


def test_split_sections():

    documents = [
        Document(
            page_content=(
                "Corporate Guide\n"
                "1. Installation\n"
                "Install the VPN client.\n"
                "2. Configuration\n"
                "Enter the server address."
            ),
            metadata={"page": 0}
        )
    ]

    sections = split_sections(documents)

    assert len(sections) == 2

    assert sections[0].metadata["section"] == "1. Installation"
    assert sections[1].metadata["section"] == "2. Configuration"

    assert sections[0].page_content.startswith("Corporate Guide")
    assert sections[1].page_content.startswith("2. Configuration")


def test_section_across_pages():

    documents = [
        Document(
            page_content="1. Troubleshooting\nCheck the network.",
            metadata={"page": 0}
        ),
        Document(
            page_content=(
                "Restart the router.\n"
                "2. Support\n"
                "Contact IT."
            ),
            metadata={"page": 1}
        )
    ]

    sections = split_sections(documents)

    assert len(sections) == 3

    assert sections[0].metadata["section"] == "1. Troubleshooting"
    assert sections[1].metadata["section"] == "1. Troubleshooting"
    assert sections[2].metadata["section"] == "2. Support"

    assert sections[1].metadata["page"] == 1
    assert sections[1].page_content == "Restart the router."


def test_document_without_headings():

    documents = [
        Document(page_content="Install the VPN client.")
    ]

    sections = split_sections(documents)

    assert len(sections) == 1
    assert sections[0].page_content == documents[0].page_content
    assert sections[0].metadata["section"] is None


def test_section_offsets():

    documents = [
        Document(
            page_content=(
                "1. Installation\nInstall the client.\n"
                "2. Support\nContact IT."
            ),
            metadata={"page": 0}
        )
    ]

    sections = split_sections(documents)

    for section in sections:

        start = section.metadata["section_start_index"]
        end = start + len(section.page_content)

        assert documents[0].page_content[start:end] == section.page_content