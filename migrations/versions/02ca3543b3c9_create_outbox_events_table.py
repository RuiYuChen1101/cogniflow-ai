"""create outbox events table

Revision ID: 02ca3543b3c9
Revises: f88a412eb72b
Create Date: 2026-12-24 05:05:30.930375

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = '02ca3543b3c9'
down_revision: str | Sequence[str] | None = 'f88a412eb72b'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:

    op.create_table(
        "outbox_events",

        sa.Column(
            "id",
            sa.Uuid(),
            primary_key=True,
        ),

        sa.Column(
            "ticket_id",
            sa.Uuid(),
            sa.ForeignKey("tickets.id"),
            nullable=False,
        ),

        sa.Column(
            "event_type",
            sa.String(50),
            nullable=False,
        ),

        sa.Column(
            "payload",
            sa.JSON(),
            nullable=False,
        ),

        sa.Column(
            "status",
            sa.String(20),
            nullable=False,
            server_default="pending",
        ),

        sa.Column(
            "attempts",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),

        sa.Column(
            "available_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),

        sa.Column(
            "sent_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),

        sa.Column(
            "last_error",
            sa.Text(),
            nullable=True,
        ),

        sa.UniqueConstraint(
            "ticket_id",
            "event_type",
            name="uq_outbox_ticket_event",
        ),
    )

    op.create_index(
        "ix_outbox_due",
        "outbox_events",
        ["status", "available_at"],
    )


def downgrade() -> None:

    op.drop_table("outbox_events")
