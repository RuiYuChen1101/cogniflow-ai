from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from backend.database import SessionLocal
from backend.models import Ticket


def create_ticket(
    thread_id: UUID,
    question: str
) -> UUID:

    stmt = (
        insert(Ticket)
        .values(
            thread_id=thread_id,
            question=question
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

            ticket_id = db.execute(query).scalar_one()

        return ticket_id