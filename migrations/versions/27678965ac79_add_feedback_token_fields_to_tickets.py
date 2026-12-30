"""add feedback token fields to tickets

Revision ID: 27678965ac79
Revises: 7141313b05f5
Create Date: 2026-12-27 14:30:43.831076

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = '27678965ac79'
down_revision: str | Sequence[str] | None = '7141313b05f5'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:

    op.add_column(
        "tickets",
        sa.Column(
            "feedback_token_hash",
            sa.String(length=64),
            nullable=True,
        ),
    )

    op.add_column(
        "tickets",
        sa.Column(
            "feedback_token_expires_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )


def downgrade() -> None:

    op.drop_column("tickets", "feedback_token_expires_at")
    op.drop_column("tickets", "feedback_token_hash")
