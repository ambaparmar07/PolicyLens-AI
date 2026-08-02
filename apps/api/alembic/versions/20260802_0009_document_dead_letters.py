"""Add document_dead_letters table.

Revision ID: 20260802_0009
Revises: 20260802_0008
Create Date: 2026-08-02 13:45:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260802_0009"
down_revision: str | None = "20260802_0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "document_dead_letters",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("job_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("outbox_event_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column("error_code", sa.String(length=100), nullable=False),
        sa.Column("safe_error_message", sa.Text(), nullable=False),
        sa.Column("stack_summary", sa.Text(), nullable=True),
        sa.Column("attempt_count", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "payload_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_document_dead_letters_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["document_processing_jobs.id"],
            name=op.f("fk_document_dead_letters_job_id_document_processing_jobs"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["outbox_event_id"],
            ["document_outbox_events.id"],
            name=op.f("fk_document_dead_letters_outbox_event_id_document_outbox_events"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name=op.f("fk_document_dead_letters_workspace_id_workspaces"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_dead_letters")),
    )

    op.create_index(
        op.f("ix_document_dead_letters_document_id"),
        "document_dead_letters",
        ["document_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_document_dead_letters_error_code"),
        "document_dead_letters",
        ["error_code"],
        unique=False,
    )
    op.create_index(
        op.f("ix_document_dead_letters_job_id"),
        "document_dead_letters",
        ["job_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_document_dead_letters_outbox_event_id"),
        "document_dead_letters",
        ["outbox_event_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_document_dead_letters_workspace_id"),
        "document_dead_letters",
        ["workspace_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_table("document_dead_letters")
