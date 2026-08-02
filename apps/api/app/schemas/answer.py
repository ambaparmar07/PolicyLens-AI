from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.answer import AnswerStatus
from app.retrieval.models import RetrievalStrategy


class AnswerCreateRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    retrieval_strategy: RetrievalStrategy = RetrievalStrategy.HYBRID_RERANKED
    document_ids: list[UUID] = Field(default_factory=list)
    rewrite_query: bool | None = None
    result_limit: int = Field(default=5, ge=1, le=50)
    allow_weak_evidence: bool | None = None
    include_debug: bool = False


class AnswerClaimResponse(BaseModel):
    claim_id: str
    text: str
    citation_ids: list[str]
    answer_part_id: str | None = None


class AnswerCitationResponse(BaseModel):
    citation_id: str
    chunk_id: UUID
    document_id: UUID
    document_title: str
    original_filename: str
    section_title: str | None
    page_start: int | None
    page_end: int | None
    chunk_index: int
    quoted_text: str
    relevance_score: float | None
    reranker_score: float | None
    retrieval_method: str


class AnswerLatencyResponse(BaseModel):
    total_ms: float
    retrieval_ms: float
    generation_ms: float
    validation_ms: float


class GroundedAnswerResponse(BaseModel):
    id: UUID
    status: str
    question: str
    answer: str
    claims: list[AnswerClaimResponse]
    citations: list[AnswerCitationResponse]
    evidence_status: str
    conflicting_sources: list[str]
    retrieval_strategy: str
    query_rewritten: bool
    search_query: str
    prompt_version: str
    model: str
    provider: str
    latency: AnswerLatencyResponse
    created_at: datetime
    debug: dict[str, object] | None = None


class AnswerHistoryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    question: str
    answer_status: AnswerStatus
    answer_text: str | None
    evidence_status: str | None
    model_name: str | None
    prompt_version: str | None
    created_at: datetime


class AnswerHistoryListResponse(BaseModel):
    items: list[AnswerHistoryItem]
    total: int
    limit: int
    offset: int
