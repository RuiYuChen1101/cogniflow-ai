from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from backend.db.database import SessionLocal
from backend.db.models import OutboxEvent, Ticket


# Insert a ticket with unique thread id
def create_ticket(
    thread_id: UUID,
    question: str,
    requester_email: str | None = None,
) -> UUID:

    stmt = (
        insert(Ticket)
        .values(
            thread_id=thread_id,
            question=question,
            requester_email=requester_email,
        )
        .on_conflict_do_nothing(
            index_elements=[Ticket.thread_id]
        )
        .returning(Ticket.id)
    )

    with SessionLocal.begin() as db:

        ticket_id = db.scalar(stmt)

        if ticket_id is None:

            query = select(Ticket.id).where(
                Ticket.thread_id == thread_id
            )

            return db.execute(query).scalar_one()

        event = OutboxEvent(
            ticket_id=ticket_id,
            event_type="ticket.created",
            payload={
                "ticket_id": str(ticket_id),
                "question": question,
                "department": None,
                "status": "open",
            },
        )

        db.add(event)

    return ticket_id


class TicketStatusConflict(Exception):
    pass


# Start to procecess a ticket
def start_ticket(
    db: Session,
    ticket_id: UUID
) -> Ticket | None:

    with db.begin():

        ticket = db.get(
            Ticket,
            ticket_id,

            # Avoid resolving by diferent assistant
            with_for_update=True
        )

        if ticket is None:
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
    resolution: str
) -> Ticket | None:

    with db.begin():

        ticket = db.get(
            Ticket,
            ticket_id,
            with_for_update=True
        )

        if ticket is None:
            return None

        if ticket.status != "in_progress":

            raise TicketStatusConflict(
                "Only in-progress tickets can be resolved"
            )

        ticket.resolution = resolution

        ticket.status = "resolved"
        
        if ticket.requester_email:

            event = OutboxEvent(
                ticket_id=ticket.id,
                event_type="ticket.resolved",
                payload={
                    "ticket_id": str(ticket.id),
                    "requester_email": ticket.requester_email,
                    "question": ticket.question,
                    "resolution": ticket.resolution,
                    "status": ticket.status,
                },
            )

            db.add(event)

    return ticket


# Close tickets
def close_ticket(
    db: Session,
    ticket_id: UUID
) -> Ticket | None:

    with db.begin():

        ticket = db.get(
            Ticket,
            ticket_id,
            with_for_update=True
        )

        if ticket is None:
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
) -> Ticket | None:

    with db.begin():

        ticket = db.get(
            Ticket,
            ticket_id,
            with_for_update=True,
        )

        if ticket is None:
            return None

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

        ticket.status = "closed"

    return ticket