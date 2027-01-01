from enum import Enum
from typing import Literal

from sqlalchemy.orm import Session

from backend.db.models import Department, Employee, Ticket

TicketAction = Literal["read", "start", "resolve", "close"]

class ServiceActor(Enum):
    N8N = "n8n"


TicketActor = Employee | ServiceActor

def can_access_ticket(
    db: Session,
    employee: TicketActor,
    ticket: Ticket,
    action: TicketAction,
) -> bool:

    # Restrict n8n to ticket resolution operations
    if employee is ServiceActor.N8N:
        return action in {"read", "start", "resolve"}
    
    # Reject inactive or unidentified employees
    if not employee.is_active or employee.id is None:
        return False

    # Reject unsupported actions
    if action not in {"read", "start", "resolve", "close"}:
        return False

    # Administrators have full ticket access
    if employee.role == "admin":
        return True

    if employee.role not in {"employee", "support"}:
        return False

    # Employees can read their own tickets
    if action == "read" and ticket.requester_id == employee.id:
        return True

    # Only support employees can manage department tickets
    if employee.role != "support" or not ticket.department:
        return False

    team = db.get(
        Department,
        employee.department_id,
    )

    return team is not None and team.name == ticket.department