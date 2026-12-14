import logging
from datetime import datetime
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database import get_db
from backend.document_service import process_document
from backend.models import Document

# Upload document entry
router = APIRouter(
    prefix="/api/documents",
    tags=["Documents"]
)

ALLOWED_EXTENSIONS = {".pdf", ".txt", ".md"}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024


class DocumentResponse(BaseModel):

    id: UUID
    filename: str
    department: str
    status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

def process_document_task(document_id: UUID) -> None:

    try:
        process_document(document_id)

    except Exception:
        logging.getLogger(__name__).exception(
            "Document processing failed: %s",
            document_id
        )

@router.post("", response_model=DocumentResponse, status_code=201)
def upload_document(
    file: Annotated[UploadFile, File()],
    department: Annotated[str, Form(min_length=1, max_length=100)],
    db: Annotated[Session, Depends(get_db)],
    background_tasks: BackgroundTasks
):
    # Validate filename
    filename = Path(
        (file.filename or "").replace("\\", "/")
    ).name

    extension = Path(filename).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file format"
        )

    if len(filename) > 255 or not department.strip():
        raise HTTPException(
            status_code=422,
            detail="Invalid filename or department"
        )

    # Validate file content and size, 10 MB
    content = file.file.read(MAX_UPLOAD_BYTES + 1)

    if not content:
        raise HTTPException(
            status_code=400,
            detail="Empty document"
        )

    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail="File exceeds the 10 MB limit"
        )

    # Random document ID
    document_id = uuid4()

    # Save original file
    file_path = settings.upload_dir / f"{document_id}{extension}"

    try:
        settings.upload_dir.mkdir(parents=True, exist_ok=True)
        file_path.write_bytes(content)

    except OSError as error:
        raise HTTPException(
            status_code=500,
            detail="Could not save document"
        ) from error

    # Create database record
    document = Document(
        id=document_id,
        filename=filename,
        department=department.strip(),
        status="pending"
    )

    try:
        db.add(document)
        db.commit()

    except SQLAlchemyError as error:
        logging.getLogger(__name__).exception(
            "Failed to save document metadata"
        )
        
        db.rollback()
        file_path.unlink(missing_ok=True)

        raise HTTPException(
            status_code=503,
            detail="Could not save document metadata"
        ) from error

    # Add background task
    background_tasks.add_task(
        process_document_task,
        document.id
    )
    # Return document information
    return DocumentResponse.model_validate(document)


@router.get("/{document_id}", response_model=DocumentResponse)
def get_document(
    document_id: UUID,
    db: Annotated[Session, Depends(get_db)]
):

    document = db.get(Document, document_id)

    if document is None:
        raise HTTPException(
            status_code=404,
            detail="Document not found"
        )

    return DocumentResponse.model_validate(document)