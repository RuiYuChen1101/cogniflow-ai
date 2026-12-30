"""add feedback fields to tickets

Revision ID: 7141313b05f5
Revises: 794d3e4008c0
Create Date: 2026-12-27 11:37:11.578661

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = '7141313b05f5'
down_revision: str | Sequence[str] | None = '794d3e4008c0'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:

    op.add_column(
        "tickets",
        sa.Column(
            "feedback_solved",
            sa.Boolean(),
            nullable=True,
        ),
    )

    op.add_column(
        "tickets",
        sa.Column(
            "feedback_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )


def downgrade() -> None:

    op.drop_column("tickets", "feedback_at")
    op.drop_column("tickets", "feedback_solved")
