from unittest.mock import Mock
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from backend.db.models import Department, Employee, Ticket
from backend.services.ticket_permissions import can_access_ticket


@pytest.mark.parametrize(
    "role, owner, team, active, expected",
    [
        ("employee", True, "Finance", True, {"read"}),
        ("employee", False, "IT", True, set()),
        ("support", False, "HR", True, set()),
        ("support", True, "HR", True, {"read"}),
        ("support", False, "IT", True, {"read", "start", "resolve", "close"}),
        ("admin", False, "HR", True, {"read", "start", "resolve", "close"}),
        ("admin", False, "IT", False, set()),
    ],
)

def test_ticket_permissions(
    role,
    owner,
    team,
    active,
    expected,
):

    db = Mock(spec=Session)

    department = Department(
        id=uuid4(),
        name=team,
    )

    db.get.return_value = department

    employee = Employee(
        id=uuid4(),
        department_id=department.id,
        role=role,
        is_active=active,
    )

    ticket = Ticket(
        requester_id=employee.id if owner else uuid4(),
        department="IT",
    )

    for action in ("read", "start", "resolve", "close"):

        assert can_access_ticket(
            db,
            employee,
            ticket,
            action,
        ) == (action in expected)