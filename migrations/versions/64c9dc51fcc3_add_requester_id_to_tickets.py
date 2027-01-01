"""add requester id to tickets

Revision ID: 64c9dc51fcc3
Revises: 0ec69b5ea09a
Create Date: 2026-12-31 10:37:40.311087

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = '64c9dc51fcc3'
down_revision: str | Sequence[str] | None = '0ec69b5ea09a'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:

    op.add_column(
        "tickets",
        sa.Column(
            "requester_id",
            sa.Uuid(),
            nullable=True,
        ),
    )

    op.create_foreign_key(
        "fk_tickets_requester_id",
        "tickets",
        "employees",
        ["requester_id"],
        ["id"],
    )

    op.create_index(
        "ix_tickets_requester_id",
        "tickets",
        ["requester_id"],
    )


def downgrade() -> None:

    op.drop_index(
        "ix_tickets_requester_id",
        table_name="tickets",
    )

    op.drop_constraint(
        "fk_tickets_requester_id",
        "tickets",
        type_="foreignkey",
    )

    op.drop_column(
        "tickets",
        "requester_id",
    )
