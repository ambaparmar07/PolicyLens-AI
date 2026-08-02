from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import TimestampMixin

if TYPE_CHECKING:
    from app.models.document import Document
    from app.models.document_chunk import DocumentChunk
    from app.models.workspace import Workspace


class AnswerStatus(StrEnum):
    PROCESSING = "processing"
    ANSWERED = "answered"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    CONFLICTING_EVIDENCE = "conflicting_evidence"
    FAILED = "failed"


class AnswerRequest(TimestampMixin, Base):
    __tablename__ = "answer_requests"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    question: Mapped[str] = mapped_column(Text, nullable=False)
    original_query: Mapped[str] = mapped_column(Text, nullable=False)
    search_query: Mapped[str | None] = mapped_column(Text)
    query_rewritten: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    retrieval_strategy: Mapped[str] = mapped_column(String(30), nullable=False)
    evidence_status: Mapped[str | None] = mapped_column(String(30), index=True)
    answer_status: Mapped[AnswerStatus] = mapped_column(
        Enum(
            AnswerStatus,
            name="answer_status",
            values_callable=lambda enum: [item.value for item in enum],
        ),
        nullable=False,
        default=AnswerStatus.PROCESSING,
        server_default=AnswerStatus.PROCESSING.value,
        index=True,
    )
    answer_text: Mapped[str | None] = mapped_column(Text)
    prompt_version: Mapped[str | None] = mapped_column(String(50))
    model_name: Mapped[str | None] = mapped_column(String(200))
    provider_name: Mapped[str | None] = mapped_column(String(100))
    total_latency_ms: Mapped[float | None] = mapped_column(Float)
    retrieval_latency_ms: Mapped[float | None] = mapped_column(Float)
    generation_latency_ms: Mapped[float | None] = mapped_column(Float)
    validation_latency_ms: Mapped[float | None] = mapped_column(Float)
    repair_attempted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    error_code: Mapped[str | None] = mapped_column(String(100))

    workspace: Mapped[Workspace] = relationship(back_populates="answer_requests", lazy="raise")
    claims: Mapped[list[AnswerClaim]] = relationship(
        back_populates="answer_request",
        lazy="selectin",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="AnswerClaim.claim_index",
    )
    citations: Mapped[list[AnswerCitation]] = relationship(
        back_populates="answer_request",
        lazy="selectin",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="AnswerCitation.citation_label",
    )


Index("ix_answer_requests_created_at", AnswerRequest.created_at)


class AnswerClaim(Base):
    __tablename__ = "answer_claims"
    __table_args__ = (
        CheckConstraint("claim_index >= 0", name="claim_index_non_negative"),
        UniqueConstraint(
            "answer_request_id",
            "claim_index",
            name="uq_answer_claims_answer_request_id_claim_index",
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    answer_request_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("answer_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    claim_index: Mapped[int] = mapped_column(Integer, nullable=False)
    claim_text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default="now()"
    )

    answer_request: Mapped[AnswerRequest] = relationship(back_populates="claims", lazy="raise")
    citations: Mapped[list[AnswerCitation]] = relationship(back_populates="claim", lazy="selectin")


class AnswerCitation(Base):
    __tablename__ = "answer_citations"
    __table_args__ = (CheckConstraint("chunk_index >= 0", name="chunk_index_non_negative"),)

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    answer_request_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("answer_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    claim_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("answer_claims.id", ondelete="CASCADE"),
        index=True,
    )
    citation_label: Mapped[str] = mapped_column(String(20), nullable=False)
    chunk_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("document_chunks.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    source_chunk_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        nullable=False,
        index=True,
    )
    document_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    quoted_text: Mapped[str] = mapped_column(Text, nullable=False)
    document_title: Mapped[str] = mapped_column(String(255), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    section_title: Mapped[str | None] = mapped_column(String(500))
    page_start: Mapped[int | None] = mapped_column(Integer)
    page_end: Mapped[int | None] = mapped_column(Integer)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    relevance_score: Mapped[float | None] = mapped_column(Float)
    reranker_score: Mapped[float | None] = mapped_column(Float)
    retrieval_method: Mapped[str] = mapped_column(String(30), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default="now()"
    )

    answer_request: Mapped[AnswerRequest] = relationship(back_populates="citations", lazy="raise")
    claim: Mapped[AnswerClaim | None] = relationship(back_populates="citations", lazy="raise")
    chunk: Mapped[DocumentChunk | None] = relationship(lazy="raise")
    document: Mapped[Document] = relationship(lazy="raise")
