"""Add grounded answer persistence.

Revision ID: 20260728_0004
Revises: 20260727_0003
Create Date: 2026-07-28 00:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260728_0004"
down_revision: str | None = "20260727_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

answer_status = postgresql.ENUM(
    "processing",
    "answered",
    "insufficient_evidence",
    "conflicting_evidence",
    "failed",
    name="answer_status",
    create_type=False,
)


def upgrade() -> None:
    answer_status.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "answer_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("original_query", sa.Text(), nullable=False),
        sa.Column("search_query", sa.Text()),
        sa.Column("query_rewritten", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("retrieval_strategy", sa.String(30), nullable=False),
        sa.Column("evidence_status", sa.String(30)),
        sa.Column(
            "answer_status",
            answer_status,
            nullable=False,
            server_default="processing",
        ),
        sa.Column("answer_text", sa.Text()),
        sa.Column("prompt_version", sa.String(50)),
        sa.Column("model_name", sa.String(200)),
        sa.Column("provider_name", sa.String(100)),
        sa.Column("total_latency_ms", sa.Float()),
        sa.Column("retrieval_latency_ms", sa.Float()),
        sa.Column("generation_latency_ms", sa.Float()),
        sa.Column("validation_latency_ms", sa.Float()),
        sa.Column("repair_attempted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("error_code", sa.String(100)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_answer_requests_workspace_id", "answer_requests", ["workspace_id"])
    op.create_index("ix_answer_requests_answer_status", "answer_requests", ["answer_status"])
    op.create_index("ix_answer_requests_evidence_status", "answer_requests", ["evidence_status"])
    op.create_index("ix_answer_requests_created_at", "answer_requests", ["created_at"])

    op.create_table(
        "answer_claims",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("answer_request_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("claim_index", sa.Integer(), nullable=False),
        sa.Column("claim_text", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("claim_index >= 0", name="ck_answer_claims_claim_index_non_negative"),
        sa.ForeignKeyConstraint(["answer_request_id"], ["answer_requests.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "answer_request_id",
            "claim_index",
            name="uq_answer_claims_answer_request_id_claim_index",
        ),
    )
    op.create_index("ix_answer_claims_answer_request_id", "answer_claims", ["answer_request_id"])

    op.create_table(
        "answer_citations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("answer_request_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("claim_id", postgresql.UUID(as_uuid=True)),
        sa.Column("citation_label", sa.String(20), nullable=False),
        sa.Column("chunk_id", postgresql.UUID(as_uuid=True)),
        sa.Column("source_chunk_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quoted_text", sa.Text(), nullable=False),
        sa.Column("document_title", sa.String(255), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("section_title", sa.String(500)),
        sa.Column("page_start", sa.Integer()),
        sa.Column("page_end", sa.Integer()),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("relevance_score", sa.Float()),
        sa.Column("reranker_score", sa.Float()),
        sa.Column("retrieval_method", sa.String(30), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("chunk_index >= 0", name="ck_answer_citations_chunk_index_non_negative"),
        sa.ForeignKeyConstraint(["answer_request_id"], ["answer_requests.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["claim_id"], ["answer_claims.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["chunk_id"], ["document_chunks.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in (
        "answer_request_id",
        "claim_id",
        "chunk_id",
        "source_chunk_id",
        "document_id",
    ):
        op.create_index(f"ix_answer_citations_{column}", "answer_citations", [column])


def downgrade() -> None:
    op.drop_table("answer_citations")
    op.drop_table("answer_claims")
    op.drop_table("answer_requests")
    answer_status.drop(op.get_bind(), checkfirst=True)
