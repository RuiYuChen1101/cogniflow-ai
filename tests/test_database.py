from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.db.models import Base, Document


def test_create_document():

    engine = create_engine("sqlite:///:memory:")

    Base.metadata.create_all(engine)

    with Session(engine) as db:

        document = Document(
            filename="vpn_guide.txt",
            department="IT",
            file_hash="a" * 64
        )

        db.add(document)
        db.commit()

        result = db.get(Document, document.id)

        assert result is not None
        assert result.filename == "vpn_guide.txt"
        assert result.department == "IT"
        assert result.status == "pending"
        assert result.id is not None
        assert result.created_at is not None

    engine.dispose()