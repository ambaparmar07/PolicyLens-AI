"""Add document_processing_jobs and document_outbox_events tables and extend document_status enum.

Revision ID: 20260802_0008
Revises: 20260729_0007
Create Date: 2026-08-02 10:45:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260802_0008"
down_revision: str | None = "20260729_0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def enum(name: str, *values: str) -> postgresql.ENUM:
    return postgresql.ENUM(*values, name=name, create_type=False)


job_type_enum = postgresql.ENUM(
    "process_and_index",
    "reprocess",
    "reindex",
    name="job_type",
    create_type=False,
)

job_status_enum = postgresql.ENUM(
    "queued",
    "validating",
    "extracting",
    "chunking",
    "embedding",
    "indexing",
    "verifying",
    "completed",
    "retrying",
    "failed",
    "cancelled",
    name="job_status",
    create_type=False,
)

outbox_status_enum = postgresql.ENUM(
    "pending",
    "published",
    "failed",
    name="outbox_status",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()

    # Add missing values to document_status enum if needed
    op.execute("ALTER TYPE document_status ADD VALUE IF NOT EXISTS 'queued'")
    op.execute("ALTER TYPE document_status ADD VALUE IF NOT EXISTS 'searchable'")

    job_type_enum.create(bind, checkfirst=True)
    job_status_enum.create(bind, checkfirst=True)
    outbox_status_enum.create(bind, checkfirst=True)

    op.create_table(
        "document_processing_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("task_id", sa.String(length=255), nullable=True),
        sa.Column(
            "job_type",
            job_type_enum,
            server_default="process_and_index",
            nullable=False,
        ),
        sa.Column(
            "status",
            job_status_enum,
            server_default="queued",
            nullable=False,
        ),
        sa.Column(
            "current_stage",
            sa.String(length=50),
            server_default="queued",
            nullable=False,
        ),
        sa.Column(
            "progress_percent",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
        sa.Column(
            "attempt_count",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
        sa.Column(
            "max_attempts",
            sa.Integer(),
            server_default="3",
            nullable=False,
        ),
        sa.Column("error_code", sa.String(length=100), nullable=True),
        sa.Column("safe_error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("input_checksum", sa.String(length=128), nullable=True),
        sa.Column(
            "processing_version",
            sa.String(length=50),
            server_default="v1",
            nullable=True,
        ),
        sa.Column("embedding_provider", sa.String(length=100), nullable=True),
        sa.Column("embedding_model", sa.String(length=200), nullable=True),
        sa.Column("embedding_dimensions", sa.Integer(), nullable=True),
        sa.Column(
            "chunking_version",
            sa.String(length=50),
            server_default="v1",
            nullable=True,
        ),
        sa.Column("result_summary", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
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
        sa.CheckConstraint(
            "progress_percent >= 0 AND progress_percent <= 100",
            name=op.f("ck_document_processing_jobs_job_progress_percent_range"),
        ),
        sa.CheckConstraint(
            "attempt_count >= 0",
            name=op.f("ck_document_processing_jobs_job_attempt_count_non_negative"),
        ),
        sa.CheckConstraint(
            "max_attempts >= 1",
            name=op.f("ck_document_processing_jobs_job_max_attempts_positive"),
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_document_processing_jobs_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name=op.f("fk_document_processing_jobs_workspace_id_workspaces"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_document_processing_jobs_created_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_processing_jobs")),
    )

    op.create_index(
        op.f("ix_document_processing_jobs_document_id"),
        "document_processing_jobs",
        ["document_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_document_processing_jobs_workspace_id"),
        "document_processing_jobs",
        ["workspace_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_document_processing_jobs_status"),
        "document_processing_jobs",
        ["status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_document_processing_jobs_task_id"),
        "document_processing_jobs",
        ["task_id"],
        unique=False,
    )
    op.create_index(
        "ix_document_processing_jobs_workspace_status",
        "document_processing_jobs",
        ["workspace_id", "status"],
        unique=False,
    )
    op.create_index(
        "uq_document_processing_jobs_active_document",
        "document_processing_jobs",
        ["document_id"],
        unique=True,
        postgresql_where=sa.text(
            "status IN ('queued', 'validating', 'extracting', 'chunking', "
            "'embedding', 'indexing', 'verifying', 'retrying')"
        ),
    )

    op.create_table(
        "document_outbox_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("job_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column(
            "payload_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column(
            "status",
            outbox_status_enum,
            server_default="pending",
            nullable=False,
        ),
        sa.Column(
            "retry_count",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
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
            name=op.f("fk_document_outbox_events_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["document_processing_jobs.id"],
            name=op.f("fk_document_outbox_events_job_id_document_processing_jobs"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name=op.f("fk_document_outbox_events_workspace_id_workspaces"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_outbox_events")),
    )

    op.create_index(
        op.f("ix_document_outbox_events_document_id"),
        "document_outbox_events",
        ["document_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_document_outbox_events_job_id"),
        "document_outbox_events",
        ["job_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_document_outbox_events_status"),
        "document_outbox_events",
        ["status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_document_outbox_events_workspace_id"),
        "document_outbox_events",
        ["workspace_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_table("document_outbox_events")
    op.drop_table("document_processing_jobs")
    bind = op.get_bind()
    outbox_status_enum.drop(bind, checkfirst=True)
    job_status_enum.drop(bind, checkfirst=True)
    job_type_enum.drop(bind, checkfirst=True)
