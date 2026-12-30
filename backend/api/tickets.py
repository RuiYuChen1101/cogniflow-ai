from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.db.database import get_db
from backend.db.models import Ticket
from backend.services.ticket_service import (
    InvalidFeedbackToken,
    TicketStatusConflict,
    close_ticket,
    resolve_ticket,
    start_ticket,
    submit_ticket_feedback,
)

router = APIRouter(
    prefix="/api/tickets",
    tags=["Tickets"]
)


Database = Annotated[Session, Depends(get_db)]


TicketStatus = Literal[
    "open",
    "in_progress",
    "resolved",
    "closed"
]


# Response model
class TicketResponse(BaseModel):

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    thread_id: UUID
    question: str
    department: str | None
    status: TicketStatus
    resolution: str | None
    feedback_solved: bool | None
    feedback_at: datetime | None
    created_at: datetime

# Request model
class ResolveTicketRequest(BaseModel):

    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid"
    )

    resolution: str = Field(
        min_length=1,
        max_length=5000
    )

class TicketFeedbackRequest(BaseModel):

    model_config = ConfigDict(extra="forbid")

    solved: StrictBool

    feedback_token: str = Field(
        min_length=1,
        max_length=256,
    )

# List tickets
@router.get("", response_model=list[TicketResponse])
def list_tickets(
    db: Database,
    status: TicketStatus | None = None,
    department: str | None = Query(
        None,
        min_length=1,
        max_length=100
    ),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):

    stmt = select(Ticket)

    if status is not None:

        stmt = stmt.where(
            Ticket.status == status
        )

    if department is not None:

        stmt = stmt.where(
            Ticket.department == department
        )

    stmt = (
        stmt.order_by(
            Ticket.created_at.desc(),
            Ticket.id.desc()
        )
        .limit(limit)
        .offset(offset)
    )

    try:

        return db.scalars(stmt).all()

    except SQLAlchemyError as error:

        raise HTTPException(
            status_code=503,
            detail="Ticket database unavailable"
        ) from error


# Get ticket by ID
@router.get(
    "/{ticket_id}",
    response_model=TicketResponse
)
def get_ticket(
    ticket_id: UUID,
    db: Database
):

    try:

        ticket = db.get(Ticket, ticket_id)

    except SQLAlchemyError as error:

        raise HTTPException(
            status_code=503,
            detail="Ticket database unavailable"
        ) from error

    if ticket is None:

        raise HTTPException(
            status_code=404,
            detail="Ticket not found"
        )

    return ticket


# Start processing a ticket
@router.post(
    "/{ticket_id}/start",
    response_model=TicketResponse
)
def start_ticket_endpoint(
    ticket_id: UUID,
    db: Database
):

    try:

        ticket = start_ticket(
            db,
            ticket_id
        )

    except TicketStatusConflict as error:

        raise HTTPException(
            status_code=409,
            detail=str(error)
        ) from error


    except InvalidFeedbackToken as error:

        raise HTTPException(
            status_code=403,
            detail=str(error),
        ) from error

    except SQLAlchemyError as error:

        raise HTTPException(
            status_code=503,
            detail="Ticket database unavailable"
        ) from error

    if ticket is None:

        raise HTTPException(
            status_code=404,
            detail="Ticket not found"
        )

    return ticket


# Resolve a ticket
@router.post(
    "/{ticket_id}/resolve",
    response_model=TicketResponse
)
def resolve_ticket_endpoint(
    ticket_id: UUID,
    request: ResolveTicketRequest,
    db: Database
):

    try:

        ticket = resolve_ticket(
            db,
            ticket_id,
            request.resolution
        )

    except TicketStatusConflict as error:

        raise HTTPException(
            status_code=409,
            detail=str(error)
        ) from error

    except SQLAlchemyError as error:

        raise HTTPException(
            status_code=503,
            detail="Ticket database unavailable"
        ) from error

    if ticket is None:

        raise HTTPException(
            status_code=404,
            detail="Ticket not found"
        )

    return ticket


# Close a resolved ticket
@router.post(
    "/{ticket_id}/close",
    response_model=TicketResponse
)
def close_ticket_endpoint(
    ticket_id: UUID,
    db: Database
):

    try:

        ticket = close_ticket(
            db,
            ticket_id
        )

    except TicketStatusConflict as error:

        raise HTTPException(
            status_code=409,
            detail=str(error)
        ) from error

    except SQLAlchemyError as error:

        raise HTTPException(
            status_code=503,
            detail="Ticket database unavailable"
        ) from error

    if ticket is None:

        raise HTTPException(
            status_code=404,
            detail="Ticket not found"
        )

    return ticket


# Submit User Feedback
@router.post(
    "/{ticket_id}/feedback",
    response_model=TicketResponse,
)
def submit_ticket_feedback_endpoint(
    ticket_id: UUID,
    request: TicketFeedbackRequest,
    db: Database,
):

    try:

        ticket = submit_ticket_feedback(
            db=db,
            ticket_id=ticket_id,
            solved=request.solved,
            feedback_token=request.feedback_token,
        )

    except TicketStatusConflict as error:

        raise HTTPException(
            status_code=409,
            detail=str(error),
        ) from error

    
    except SQLAlchemyError as error:

        raise HTTPException(
            status_code=503,
            detail="Ticket database unavailable",
        ) from error

    except InvalidFeedbackToken as error:

        raise HTTPException(
            status_code=403,
            detail=str(error),
        ) from error

    if ticket is None:

        raise HTTPException(
            status_code=404,
            detail="Ticket not found",
        )

    return ticket