"""Add multi-turn conversations and messages.

Revision ID: 20260728_0005
Revises: 20260728_0004
Create Date: 2026-07-28 17:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260728_0005"
down_revision: str | None = "20260728_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

conversation_status = postgresql.ENUM(
    "active", "archived", "deleted", name="conversation_status", create_type=False
)
message_role = postgresql.ENUM(
    "user", "assistant", "system_note", name="conversation_message_role", create_type=False
)
message_status = postgresql.ENUM(
    "processing",
    "completed",
    "failed",
    "cancelled",
    name="conversation_message_status",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    conversation_status.create(bind, checkfirst=True)
    message_role.create(bind, checkfirst=True)
    message_status.create(bind, checkfirst=True)
    op.create_table(
        "conversations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column(
            "status",
            conversation_status,
            nullable=False,
            server_default="active",
        ),
        sa.Column(
            "default_retrieval_strategy",
            sa.String(30),
            nullable=False,
            server_default="hybrid_reranked",
        ),
        sa.Column(
            "query_rewrite_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column(
            "document_filter_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="[]",
        ),
        sa.Column("last_message_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_conversations_workspace_id", "conversations", ["workspace_id"])
    op.create_index("ix_conversations_status", "conversations", ["status"])
    op.create_index("ix_conversations_created_at", "conversations", ["created_at"])
    op.create_index("ix_conversations_last_message_at", "conversations", ["last_message_at"])

    op.create_table(
        "conversation_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reply_to_message_id", postgresql.UUID(as_uuid=True)),
        sa.Column("role", message_role, nullable=False),
        sa.Column("status", message_status, nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("standalone_query", sa.Text()),
        sa.Column("answer_request_id", postgresql.UUID(as_uuid=True)),
        sa.Column("model_name", sa.String(200)),
        sa.Column("prompt_version", sa.String(50)),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column("token_count", sa.Integer()),
        sa.Column("error_code", sa.String(100)),
        sa.Column("idempotency_key", sa.String(100)),
        sa.Column(
            "history_message_ids_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="[]",
        ),
        sa.Column(
            "document_filter_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="[]",
        ),
        sa.Column("context_classification", sa.String(30)),
        sa.Column("resolution_method", sa.String(50)),
        sa.Column("resolution_confidence", sa.String(20)),
        sa.Column(
            "resolution_metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="{}",
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(
            "sequence_number >= 0",
            name="ck_conversation_messages_sequence_number_non_negative",
        ),
        sa.ForeignKeyConstraint(["answer_request_id"], ["answer_requests.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["reply_to_message_id"], ["conversation_messages.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "conversation_id",
            "sequence_number",
            name="uq_conversation_messages_conversation_sequence",
        ),
    )
    for column in (
        "conversation_id",
        "workspace_id",
        "reply_to_message_id",
        "answer_request_id",
        "status",
        "created_at",
    ):
        op.create_index(f"ix_conversation_messages_{column}", "conversation_messages", [column])
    op.create_index(
        "uq_conversation_messages_idempotency",
        "conversation_messages",
        ["conversation_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )
    op.create_index(
        "uq_conversation_messages_processing_assistant",
        "conversation_messages",
        ["conversation_id"],
        unique=True,
        postgresql_where=sa.text("role = 'assistant' AND status = 'processing'"),
    )


def downgrade() -> None:
    op.drop_table("conversation_messages")
    op.drop_table("conversations")
    message_status.drop(op.get_bind(), checkfirst=True)
    message_role.drop(op.get_bind(), checkfirst=True)
    conversation_status.drop(op.get_bind(), checkfirst=True)
