"""create departments and employees tables

Revision ID: 0ec69b5ea09a
Revises: 12a0e3c01060
Create Date: 2026-12-31 09:24:04.774368

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = '0ec69b5ea09a'
down_revision: str | Sequence[str] | None = '12a0e3c01060'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:

    # Create departments table
    op.create_table(
        "departments",

        sa.Column(
            "id",
            sa.Uuid(),
            primary_key=True,
        ),

        sa.Column(
            "name",
            sa.String(100),
            nullable=False,
            unique=True,
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )

    # Create employees table
    op.create_table(
        "employees",

        sa.Column(
            "id",
            sa.Uuid(),
            primary_key=True,
        ),

        sa.Column(
            "full_name",
            sa.String(150),
            nullable=False,
        ),

        sa.Column(
            "email",
            sa.String(254),
            nullable=False,
            unique=True,
        ),

        sa.Column(
            "password_hash",
            sa.String(255),
            nullable=False,
        ),

        sa.Column(
            "department_id",
            sa.Uuid(),
            sa.ForeignKey("departments.id"),
            nullable=False,
        ),

        sa.Column(
            "role",
            sa.String(20),
            server_default="employee",
            nullable=False,
        ),

        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.true(),
            nullable=False,
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),

        sa.CheckConstraint(
            "role IN ('employee', 'support', 'admin')",
            name="ck_employee_role",
        ),
    )

    # Create department index
    op.create_index(
        "ix_employees_department_id",
        "employees",
        ["department_id"],
    )


def downgrade() -> None:

    op.drop_index(
        "ix_employees_department_id",
        table_name="employees",
    )

    op.drop_table("employees")
    op.drop_table("departments")
