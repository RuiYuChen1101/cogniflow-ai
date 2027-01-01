from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.core.feedback_token import (
    encrypt_feedback_token,
    generate_feedback_token,
    get_feedback_token_expiration,
    hash_feedback_token,
    verify_feedback_token,
)
from backend.db.database import SessionLocal
from backend.db.models import Employee, OutboxEvent, Ticket
from backend.services.ticket_permissions import (
    TicketActor,
    can_access_ticket,
)


# Insert a ticket with unique thread id
# Next Step Notification Worker
def create_ticket(
    thread_id: UUID,
    question: str,
    requester_email: str | None = None,
    department: str | None = None,
    *,
    requester_id: UUID | None = None,
) -> UUID:

    with SessionLocal.begin() as db:

        # Retrieve authenticated employee
        if requester_id is not None:

            employee = db.get(Employee, requester_id)

            if employee is None or not employee.is_active:
                raise TicketStatusConflict(
                    "Requester unavailable"
                )

            requester_email = employee.email

        stmt = (
            insert(Ticket)
            .values(
                thread_id=thread_id,
                question=question,
                requester_id=requester_id,
                requester_email=requester_email,
                department=department,
            )
            .on_conflict_do_nothing(
                index_elements=[Ticket.thread_id]
            )
            .returning(Ticket.id)
        )

        ticket_id = db.scalar(stmt)

        if ticket_id is None:

            existing_id = db.scalar(
                select(Ticket.id).where(
                    Ticket.thread_id == thread_id,
                    Ticket.requester_id == requester_id,
                )
            )

            if existing_id is None:
                raise TicketStatusConflict(
                    "Workflow requester mismatch"
                )

            return existing_id

        event = OutboxEvent(
            ticket_id=ticket_id,
            event_type="ticket.created",
            payload={
                "ticket_id": str(ticket_id),
                "question": question,
                "department": department,
                "status": "open",
            },
        )

        db.add(event)

    return ticket_id


class TicketStatusConflict(Exception):
    pass

class InvalidFeedbackToken(Exception):
    pass

# Start to procecess a ticket
def start_ticket(
    db: Session,
    ticket_id: UUID,
    *,
    actor: TicketActor,
) -> Ticket | None:

    with db.begin():

        ticket = db.get(
            Ticket,
            ticket_id,

            # Avoid resolving by diferent assistant
            with_for_update=True
        )

        if ticket is None or not can_access_ticket(
            db, actor, ticket, "start"
        ):
            return None

        if ticket.status != "open":

            raise TicketStatusConflict(
                "Only open tickets can be started"
            )

        ticket.status = "in_progress"

    return ticket


# Upload a resolution to a ticket
def resolve_ticket(
    db: Session,
    ticket_id: UUID,
    resolution: str,
    *,
    actor: TicketActor,
) -> Ticket | None:

    with db.begin():

        ticket = db.get(
            Ticket,
            ticket_id,
            with_for_update=True,
        )

        if ticket is None or not can_access_ticket(
            db, actor, ticket, "resolve"
        ):
            return None

        if ticket.status != "in_progress":

            raise TicketStatusConflict(
                "Only in-progress tickets can be resolved"
            )

        ticket.resolution = resolution
        ticket.status = "resolved"

        if ticket.requester_email:

            token = generate_feedback_token()
            ticket.feedback_token_hash = hash_feedback_token(token)
            ticket.feedback_token_expires_at = (
                get_feedback_token_expiration()
            )

            encrypted_token = encrypt_feedback_token(token)

            # Create notification event
            event = OutboxEvent(
                ticket_id=ticket.id,
                event_type="ticket.resolved",
                payload={
                    "ticket_id": str(ticket.id),
                    "requester_email": ticket.requester_email,
                    "question": ticket.question,
                    "resolution": ticket.resolution,
                    "status": ticket.status,
                    "encrypted_feedback_token": encrypted_token,
                },
            )

            db.add(event)

    return ticket


# Close tickets
def close_ticket(
    db: Session,
    ticket_id: UUID,
    *,
    actor: TicketActor,
) -> Ticket | None:

    with db.begin():

        ticket = db.get(
            Ticket,
            ticket_id,
            with_for_update=True
        )

        if ticket is None or not can_access_ticket(
            db, actor, ticket, "close"
        ):
            return None

        if ticket.status != "resolved":

            raise TicketStatusConflict(
                "Only resolved tickets can be closed"
            )

        ticket.status = "closed"

    return ticket


# Submit feedback and close the ticket
def submit_ticket_feedback(
    db: Session,
    ticket_id: UUID,
    solved: bool,
    feedback_token: str,
) -> Ticket | None:

    with db.begin():

        ticket = db.get(
            Ticket,
            ticket_id,
            with_for_update=True,
        )

        if ticket is None:
            return None

        if (ticket.feedback_token_hash is None or ticket.feedback_token_expires_at is None):
            raise InvalidFeedbackToken(
                "Invalid or expired feedback token"
            )

        if not verify_feedback_token(token=feedback_token, stored_hash=ticket.feedback_token_hash, expires_at=ticket.feedback_token_expires_at,):
            raise InvalidFeedbackToken(
                "Invalid or expired feedback token"
            )

        if ticket.feedback_solved is not None:

            raise TicketStatusConflict(
                "Feedback has already been submitted"
            )

        if ticket.status != "resolved":

            raise TicketStatusConflict(
                "Only resolved tickets can receive feedback"
            )

        ticket.feedback_solved = solved
        ticket.feedback_at = datetime.now(UTC)

        ticket.feedback_token_hash = None
        ticket.feedback_token_expires_at = None

        ticket.status = "closed"

        if solved:
            db.add(
                OutboxEvent(
                    ticket_id=ticket.id,
                    event_type="knowledge.requested",
                    payload={},
                )
            )

    return ticket