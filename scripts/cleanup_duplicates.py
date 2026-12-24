import argparse
from pathlib import Path
from uuid import UUID

from qdrant_client.models import FieldCondition, Filter, MatchValue
from sqlalchemy import select

from backend.core.config import settings
from backend.db.database import SessionLocal
from backend.db.models import Document
from genai.vectorstore.qdrant import (
    delete_document_points,
    get_qdrant_client,
)


def cleanup_duplicates(keep_id: UUID, apply: bool = False) -> None:

    with SessionLocal() as db:

        # Find the document to keep
        keep_document = db.get(Document, keep_id)

        if keep_document is None:
            raise ValueError("Document not found")

        if keep_document.status != "indexed":
            raise ValueError("The retained document must be indexed")

        if keep_document.file_hash is None:
            raise ValueError("Document has no file hash")

        # Find duplicate documents in the same department
        duplicates = db.scalars(
            select(Document).where(
                Document.department == keep_document.department,
                Document.file_hash == keep_document.file_hash,
                Document.id != keep_id
            )
        ).all()

        if any(d.status == "processing" for d in duplicates):
            raise ValueError("A duplicate document is still processing")

        print(f"KEEP: {keep_document.id}")

        for document in duplicates:

            print(
                f"REMOVE: {document.id} | "
                f"{document.filename} | "
                f"{document.status}"
            )

        print(f"Duplicate documents: {len(duplicates)}")

        # Dry run by default
        if not apply:
            print("Dry run: no data was modified.")
            return

        backup_dir = Path("data/duplicate_backup")
        backup_dir.mkdir(parents=True, exist_ok=True)

        client = get_qdrant_client()

        try:

            # Verify that the retained document has indexed points
            keep_filter = Filter(
                must=[
                    FieldCondition(
                        key="document_id",
                        match=MatchValue(value=str(keep_id))
                    )
                ]
            )

            count = client.count(
                collection_name=settings.qdrant_collection,
                count_filter=keep_filter,
                exact=True
            ).count

            if count == 0:
                raise ValueError("The retained document has no points")

            for document in duplicates:

                document_id = document.id

                extension = Path(document.filename).suffix.lower()

                file_path = (
                    settings.upload_dir / f"{document_id}{extension}"
                )

                backup_path = backup_dir / file_path.name

                if backup_path.exists():
                    raise FileExistsError(backup_path)

                # 1. Delete Qdrant points
                delete_document_points(client, document_id)

                # 2. Delete PostgreSQL record
                db.delete(document)
                db.commit()

                # 3. Move the original file to backup
                if file_path.exists():
                    file_path.rename(backup_path)

                print(f"Removed duplicate: {document_id}")

        finally:
            client.close()

        print("Duplicate cleanup completed.")


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument("keep_id", type=UUID)

    parser.add_argument(
        "--apply",
        action="store_true"
    )

    args = parser.parse_args()

    cleanup_duplicates(
        args.keep_id,
        apply=args.apply
    )