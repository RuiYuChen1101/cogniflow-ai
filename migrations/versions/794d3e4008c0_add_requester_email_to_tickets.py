"""add requester email to tickets

Revision ID: 794d3e4008c0
Revises: 02ca3543b3c9
Create Date: 2026-12-25 13:10:24.157813

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = '794d3e4008c0'
down_revision: str | Sequence[str] | None = '02ca3543b3c9'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:

    op.add_column(
        "tickets",
        sa.Column(
            "requester_email",
            sa.String(254),
            nullable=True,
        ),
    )


def downgrade() -> None:

    op.drop_column(
        "tickets",
        "requester_email",
    )
