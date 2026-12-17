"""Create documents table.

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:

    op.create_table(
        "documents",

        sa.Column(
            "id",
            sa.Uuid(),
            nullable=False
        ),

        sa.Column(
            "filename",
            sa.String(255),
            nullable=False
        ),

        sa.Column(
            "department",
            sa.String(100),
            nullable=False
        ),

        sa.Column(
            "status",
            sa.String(20),
            nullable=False
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False
        ),

        sa.PrimaryKeyConstraint("id")
    )


def downgrade() -> None:

    op.drop_table("documents")