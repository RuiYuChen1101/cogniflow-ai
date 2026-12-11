from pathlib import Path

from langchain_core.documents import Document
from pypdf import PdfReader


def load_document(file_path: Path) -> list[Document]:

    extension = file_path.suffix.lower()

    documents = []

    # Load PDF files
    if extension == ".pdf":

        reader = PdfReader(file_path)

        for index, page in enumerate(reader.pages):

            documents.append(
                Document(
                    page_content=page.extract_text() or "",
                    metadata={
                        "source": str(file_path),
                        "page": index
                    }
                )
            )

    # Load TXT and Markdown files
    elif extension in {".txt", ".md"}:

        documents.append(
            Document(
                page_content=file_path.read_text(
                    encoding="utf-8-sig"
                ),
                metadata={
                    "source": str(file_path)
                }
            )
        )

    else:
        raise ValueError(f"Unsupported file format: {extension}")

    # Clean text
    for document in documents:
        document.page_content = document.page_content.strip()

    # Remove empty documents
    documents = [
        document
        for document in documents
        if document.page_content
    ]

    if not documents:
        raise ValueError("Document contains no readable text")

    return documents