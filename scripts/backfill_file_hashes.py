import hashlib
from pathlib import Path

from sqlalchemy import select

from backend.core.config import settings
from backend.db.database import SessionLocal
from backend.db.models import Document


def backfill_file_hashes() -> None:

    with SessionLocal() as db:

        # Find documents without a file hash
        documents = db.scalars(
            select(Document).where(
                Document.file_hash.is_(None)
            )
        ).all()

        updated_count = 0

        for document in documents:

            extension = Path(document.filename).suffix.lower()

            file_path = (
                settings.upload_dir / f"{document.id}{extension}"
            )

            if not file_path.is_file():
                raise FileNotFoundError(
                    f"Document file not found: {file_path}"
                )

            content = file_path.read_bytes()
            file_hash = hashlib.sha256(content).hexdigest()
            document.file_hash = file_hash

            updated_count += 1

            print(f"Document: {document.filename}")
            print(f"ID: {document.id}")
            print(f"Hash: {file_hash}")
            print("-" * 60)

        db.commit()

        print(f"Updated documents: {updated_count}")


if __name__ == "__main__":
    backfill_file_hashes()