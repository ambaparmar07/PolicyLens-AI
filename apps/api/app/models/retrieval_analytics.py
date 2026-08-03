from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import Boolean, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.mixins import TimestampMixin


class SearchQueryLog(TimestampMixin, Base):
    __tablename__ = "search_query_logs"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    workspace_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    query_text: Mapped[str] = mapped_column(Text, nullable=False)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    retrieved_chunks_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    retrieved_document_ids: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default="[]"
    )
    top_chunk_ids: Mapped[list[str]] = mapped_column(JSONB, nullable=False, server_default="[]")
    citations: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, server_default="[]"
    )
    prompt_version: Mapped[str] = mapped_column(String(50), nullable=False, server_default="v1")
    embedding_model: Mapped[str] = mapped_column(
        String(100), nullable=False, server_default="text-embedding-3-small"
    )
    llm_model: Mapped[str] = mapped_column(String(100), nullable=False, server_default="gpt-4o")
    reranker_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    retrieval_strategy: Mapped[str] = mapped_column(
        String(50), nullable=False, server_default="hybrid"
    )
    temperature: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    top_k: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    answer_generated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class AnswerFeedbackLog(TimestampMixin, Base):
    __tablename__ = "answer_feedback_logs"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    workspace_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    search_query_log_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("search_query_logs.id", ondelete="SET NULL"),
        nullable=True,
    )
    thumbs_up: Mapped[bool] = mapped_column(Boolean, nullable=False)
    feedback_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_hallucination: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
