"""create tickets table

Revision ID: f88a412eb72b
Revises: 0003
Create Date: 2026-12-23 00:01:55.325818

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'f88a412eb72b'
down_revision: str | Sequence[str] | None = '0003'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:

    op.create_table(
        "tickets",

        sa.Column(
            "id",
            sa.Uuid(),
            primary_key=True
        ),

        sa.Column(
            "thread_id",
            sa.Uuid(),
            nullable=False,
            unique=True
        ),

        sa.Column(
            "question",
            sa.String(2000),
            nullable=False
        ),

        sa.Column(
            "department",
            sa.String(100),
            nullable=True
        ),

        sa.Column(
            "status",
            sa.String(20),
            nullable=False,
            server_default="open"
        ),

        sa.Column(
            "resolution",
            sa.String(),
            nullable=True
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now()
        ),
    )


def downgrade() -> None:

    op.drop_table("tickets")
