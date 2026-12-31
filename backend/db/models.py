from datetime import datetime
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy import DateTime, String, UniqueConstraint, Uuid, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass

# ORM Model
class Document(Base):

    __tablename__ = "documents"

    __table_args__ = (
        UniqueConstraint(
            "department",
            "file_hash",
            name="uq_documents_department_file_hash"
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4
    )

    filename: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )

    department: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="pending",
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    file_hash: Mapped[str | None] = mapped_column(
        String(64),
        nullable=False
    )


class Ticket(Base):

    __tablename__ = "tickets"

    id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4
    )

    thread_id: Mapped[UUID] = mapped_column(
        Uuid,
        unique=True,
        nullable=False
    )

    question: Mapped[str] = mapped_column(
        String(2000),
        nullable=False
    )

    requester_id: Mapped[UUID | None] = mapped_column(
        sa.Uuid,
        sa.ForeignKey("employees.id"),
        nullable=True,
        index=True,
    )

    requester_email: Mapped[str | None] = mapped_column(
        String(254),
        nullable=True,
    )

    department: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )

    status: Mapped[str] = mapped_column(
        String(20),
        server_default="open",
        nullable=False
    )

    resolution: Mapped[str | None] = mapped_column(
        String,
        nullable=True
    )

    feedback_solved: Mapped[bool | None] = mapped_column(
        sa.Boolean,
        nullable=True,
    )

    feedback_at: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=True,
    )

    feedback_token_hash: Mapped[str | None] = mapped_column(
        sa.String(64),
        nullable=True,
    )

    feedback_token_expires_at: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )


class OutboxEvent(Base):

    __tablename__ = "outbox_events"

    __table_args__ = (
        sa.UniqueConstraint(
            "ticket_id",
            "event_type",
            name="uq_outbox_ticket_event",
        ),
        sa.Index(
            "ix_outbox_due",
            "status",
            "available_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        sa.Uuid,
        primary_key=True,
        default=uuid4,
    )

    ticket_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("tickets.id"),
    )

    event_type: Mapped[str] = mapped_column(
        sa.String(50),
    )

    payload: Mapped[dict] = mapped_column(
        sa.JSON,
    )

    status: Mapped[str] = mapped_column(
        sa.String(20),
        server_default="pending",
    )

    attempts: Mapped[int] = mapped_column(
        server_default="0",
    )

    available_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        server_default=sa.func.now(),
    )

    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        server_default=sa.func.now(),
    )

    sent_at: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True),
    )

    last_error: Mapped[str | None] = mapped_column(
        sa.Text,
    )


class KnowledgeEntry(Base):
    __tablename__ = "knowledge_entries"

    __table_args__ = (
        sa.UniqueConstraint(
            "source_ticket_id",
            name="uq_knowledge_source_ticket",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'indexed', 'failed')",
            name="ck_knowledge_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        sa.Uuid,
        primary_key=True,
        default=uuid4,
    )

    source_ticket_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("tickets.id"),
    )

    question: Mapped[str] = mapped_column(
        sa.String(2000),
    )

    solution: Mapped[str] = mapped_column(
        sa.String(5000),
    )

    department: Mapped[str | None] = mapped_column(
        sa.String(100),
    )

    status: Mapped[str] = mapped_column(
        sa.String(20),
        server_default="pending",
    )

    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        server_default=sa.func.now(),
    )

class Department(Base):

    __tablename__ = "departments"

    id: Mapped[UUID] = mapped_column(
        sa.Uuid,
        primary_key=True,
        default=uuid4,
    )

    name: Mapped[str] = mapped_column(
        sa.String(100),
        unique=True,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        server_default=sa.func.now(),
        nullable=False,
    )


class Employee(Base):

    __tablename__ = "employees"

    __table_args__ = (
        sa.CheckConstraint(
            "role IN ('employee', 'support', 'admin')",
            name="ck_employee_role",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        sa.Uuid,
        primary_key=True,
        default=uuid4,
    )

    full_name: Mapped[str] = mapped_column(
        sa.String(150),
        nullable=False,
    )

    email: Mapped[str] = mapped_column(
        sa.String(254),
        unique=True,
        nullable=False,
    )

    password_hash: Mapped[str] = mapped_column(
        sa.String(255),
        nullable=False,
    )

    department_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("departments.id"),
        index=True,
        nullable=False,
    )

    role: Mapped[str] = mapped_column(
        sa.String(20),
        server_default="employee",
        nullable=False,
    )

    is_active: Mapped[bool] = mapped_column(
        sa.Boolean,
        server_default=sa.true(),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        server_default=sa.func.now(),
        nullable=False,
    )