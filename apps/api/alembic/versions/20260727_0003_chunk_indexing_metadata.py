"""Add chunk indexing metadata.

Revision ID: 20260727_0003
Revises: 20260725_0002
Create Date: 2026-07-27 00:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260727_0003"
down_revision: str | None = "20260725_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

chunk_index_status = postgresql.ENUM(
    "pending",
    "embedding",
    "indexed",
    "failed",
    "deleted",
    name="chunk_index_status",
    create_type=False,
)


def upgrade() -> None:
    chunk_index_status.create(op.get_bind(), checkfirst=True)
    op.add_column(
        "document_chunks",
        sa.Column("embedding_model", sa.String(length=200), nullable=True),
    )
    op.add_column(
        "document_chunks",
        sa.Column("embedding_dimensions", sa.Integer(), nullable=True),
    )
    op.add_column(
        "document_chunks",
        sa.Column("embedded_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "document_chunks",
        sa.Column("indexed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "document_chunks",
        sa.Column(
            "index_status",
            chunk_index_status,
            server_default="pending",
            nullable=False,
        ),
    )
    op.add_column(
        "document_chunks",
        sa.Column("index_error", sa.Text(), nullable=True),
    )
    op.add_column(
        "document_chunks",
        sa.Column("embedding_input_hash", sa.String(length=64), nullable=True),
    )
    op.create_index(
        op.f("ix_document_chunks_embedding_input_hash"),
        "document_chunks",
        ["embedding_input_hash"],
    )
    op.create_index(
        op.f("ix_document_chunks_index_status"),
        "document_chunks",
        ["index_status"],
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_document_chunks_index_status"),
        table_name="document_chunks",
    )
    op.drop_index(
        op.f("ix_document_chunks_embedding_input_hash"),
        table_name="document_chunks",
    )
    op.drop_column("document_chunks", "embedding_input_hash")
    op.drop_column("document_chunks", "index_error")
    op.drop_column("document_chunks", "index_status")
    op.drop_column("document_chunks", "indexed_at")
    op.drop_column("document_chunks", "embedded_at")
    op.drop_column("document_chunks", "embedding_dimensions")
    op.drop_column("document_chunks", "embedding_model")
    chunk_index_status.drop(op.get_bind(), checkfirst=True)
