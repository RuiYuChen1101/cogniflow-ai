import re

from langchain_core.documents import Document


def split_sections(documents: list[Document]) -> list[Document]:

    pattern = r"(?m)^[ \t]*\d+\.[ \t]+[^\r\n]+"

    sections = []
    current_section = None

    for document in documents:

        text = document.page_content

        headers = list(re.finditer(pattern, text))

        start = 0
        segments = []

        for header in headers:

            position = header.start()
            title = header.group().strip()

            # Keep the introduction with the first section
            if current_section is None:
                current_section = title
                continue

            # Save the previous section
            if position > start:
                segments.append(
                    (start, position, current_section)
                )
 
            # Next section
            start = position
            current_section = title

        # Add remaining section
        segments.append(
            (start, len(text), current_section)
        )

        # Create LangChain Documents
        for start, end, title in segments:

            content = text[start:end].rstrip()

            if not content.strip():
                continue

            sections.append(
                Document(
                    page_content=content,
                    metadata={
                        **document.metadata,
                        "section": title,
                        "section_start_index": start
                    }
                )
            )

    return sections