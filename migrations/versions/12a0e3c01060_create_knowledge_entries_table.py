"""create knowledge entries table

Revision ID: 12a0e3c01060
Revises: 27678965ac79
Create Date: 2026-12-28 20:51:42.604436

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '12a0e3c01060'
down_revision: Union[str, Sequence[str], None] = '27678965ac79'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "knowledge_entries",

        sa.Column(
            "id",
            sa.Uuid(),
            primary_key=True,
        ),

        sa.Column(
            "source_ticket_id",
            sa.Uuid(),
            sa.ForeignKey("tickets.id"),
            nullable=False,
        ),

        sa.Column(
            "question",
            sa.String(2000),
            nullable=False,
        ),

        sa.Column(
            "solution",
            sa.String(5000),
            nullable=False,
        ),

        sa.Column(
            "department",
            sa.String(100),
            nullable=True,
        ),

        sa.Column(
            "status",
            sa.String(20),
            nullable=False,
            server_default="pending",
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),

        sa.UniqueConstraint(
            "source_ticket_id",
            name="uq_knowledge_source_ticket",
        ),

        sa.CheckConstraint(
            "status IN ('pending', 'indexed', 'failed')",
            name="ck_knowledge_status",
        ),
    )


def downgrade() -> None:
    op.drop_table("knowledge_entries")