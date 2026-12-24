import hashlib
import logging
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
)
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.core.config import settings
from backend.db.database import get_db
from backend.db.models import Document
from backend.services.document_service import process_document
from genai.vectorstore.qdrant import delete_document_points, get_qdrant_client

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

def is_duplicate_file_error(error: IntegrityError) -> bool:

    diagnostic = getattr(error.orig, "diag", None)

    constraint_name = getattr(
        diagnostic,
        "constraint_name",
        None
    )

    if constraint_name == "uq_documents_department_file_hash":
        return True

    return (
        isinstance(error.orig, sqlite3.IntegrityError)
        and str(error.orig) ==
        "UNIQUE constraint failed: documents.department, documents.file_hash"
    )

# Upload Document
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

    file_hash = hashlib.sha256(content).hexdigest()

    # Check for existing duplicate documents
    try:

        existing_document = db.scalar(
            select(Document.id).where(
                Document.department == department,
                Document.file_hash == file_hash
            )
        )

    except SQLAlchemyError as error:

        raise HTTPException(
            status_code=503,
            detail="Could not check document metadata"
        ) from error

    if existing_document is not None:

        raise HTTPException(
            status_code=409,
            detail="Document already exists in this department"
        )

    # Random document ID
    document_id = uuid4()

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
        status="pending",
        file_hash=file_hash 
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

        if (
            isinstance(error, IntegrityError)
            and is_duplicate_file_error(error)
        ):

            raise HTTPException(
                status_code=409,
                detail="Document already exists in this department"
            ) from error

        logging.getLogger(__name__).exception(
            "Failed to save document metadata"
        )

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

# Get a Document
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

# Reindex Document Points
@router.post(
    "/{document_id}/reindex",
    response_model=DocumentResponse,
    status_code=202
)
def reindex_document(
    document_id: UUID,
    db: Annotated[Session, Depends(get_db)],
    background_tasks: BackgroundTasks
):

    try:
        document = db.get(
            Document,
            document_id,
            with_for_update=True
        )

        if document is None:
            raise HTTPException(
                status_code=404,
                detail="Document not found"
            )

        if document.status not in {"indexed", "failed"}:
            raise HTTPException(
                status_code=409,
                detail="Document cannot be reindexed"
            )

        document.status = "pending"

        db.commit()

    except SQLAlchemyError as error:

        db.rollback()

        logging.getLogger(__name__).exception(
            "Failed to schedule document reindexing"
        )

        raise HTTPException(
            status_code=503,
            detail="Could not schedule document reindexing"
        ) from error

    background_tasks.add_task(
        process_document_task,
        document.id
    )

    return DocumentResponse.model_validate(document)

# Delete Document
@router.delete(
    "/{document_id}",
    status_code=204
)
def delete_document(
    document_id: UUID,
    db: Annotated[Session, Depends(get_db)]
) -> Response:

    try:
        document = db.get(
            Document,
            document_id,
            with_for_update=True
        )

        if document is None:
            raise HTTPException(
                status_code=404,
                detail="Document not found"
            )

        if document.status in {"pending", "processing"}:
            raise HTTPException(
                status_code=409,
                detail="Document is being processed"
            )

        document.status = "deleting"
        db.commit()

        document = db.get(
            Document,
            document_id,
            populate_existing=True,
            with_for_update=True
        )

        if document is None:
            return Response(status_code=204)

        extension = Path(document.filename).suffix.lower()

        file_path = (
            settings.upload_dir /
            f"{document.id}{extension}"
        )

        # Delete Qdrant points
        client = get_qdrant_client()

        try:
            if client.collection_exists(settings.qdrant_collection):
                delete_document_points(
                    client,
                    document_id
                )
        finally:
            client.close()

        # Delete original file
        file_path.unlink(missing_ok=True)

        # Delete PostgreSQL record
        db.delete(document)
        db.commit()

    except HTTPException:
        raise

    except Exception as error:

        db.rollback()

        logging.getLogger(__name__).exception(
            "Failed to delete document"
        )

        raise HTTPException(
            status_code=503,
            detail="Could not delete document"
        ) from error

    return Response(status_code=204)

# Get a Document List
@router.get("", response_model=list[DocumentResponse])
def list_documents(
    db: Annotated[Session, Depends(get_db)],
    department: Annotated[
        str | None,
        Query(min_length=1, max_length=100)
    ] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0
):

    statement = select(Document)

    if department is not None:

        statement = statement.where(
            Document.department == department.strip()
        )

    statement = (
        statement
        .order_by(Document.created_at.desc(), Document.id.asc())
        .offset(offset)
        .limit(limit)
    )

    try:
        documents = db.scalars(statement).all()

    except SQLAlchemyError as error:

        db.rollback()

        logging.getLogger(__name__).exception(
            "Failed to list documents"
        )

        raise HTTPException(
            status_code=503,
            detail="Could not list documents"
        ) from error

    return [
        DocumentResponse.model_validate(document)
        for document in documents
    ]