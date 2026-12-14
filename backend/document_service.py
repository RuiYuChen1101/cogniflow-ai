from pathlib import Path
from uuid import UUID

from backend.config import settings
from backend.database import SessionLocal
from backend.models import Document
from genai.ingestion.pipeline import ingest_document


def process_document(document_id: UUID) -> int:

    with SessionLocal() as db:

        # document contains all the necessary information to initiate chunking and embedding process
        document = db.get(
            # Models Document
            Document,
            document_id,
            with_for_update=True
        )

        if document is None:
            raise ValueError("Document not found")

        if document.status not in {"pending", "failed"}:
            raise ValueError("Document cannot be processed")

        # Change status Processing
        document.status = "processing"
        db.commit()

        try:
            extension = Path(document.filename).suffix.lower()

            file_path = (
                settings.upload_dir / f"{document.id}{extension}"
            )

            # pipeline.py chunking and embedding process
            count = ingest_document(
                file_path=file_path,
                document_id=document.id,
                filename=document.filename,
                department=document.department
            )

        except Exception:

            db.rollback()
            document.status = "failed"
            db.commit()

            raise

        document.status = "indexed"
        db.commit()

        return count