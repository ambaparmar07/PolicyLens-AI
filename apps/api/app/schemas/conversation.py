from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.conversation import ConversationStatus, MessageRole, MessageStatus
from app.retrieval.models import RetrievalStrategy
from app.schemas.answer import (
    AnswerCitationResponse,
    AnswerClaimResponse,
    AnswerLatencyResponse,
)
from app.schemas.validators import validate_non_blank


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    default_retrieval_strategy: RetrievalStrategy = RetrievalStrategy.HYBRID_RERANKED
    query_rewrite_enabled: bool = False
    document_ids: list[UUID] = Field(default_factory=list)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        return None if value is None else validate_non_blank(value)


class ConversationUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    status: ConversationStatus | None = None
    default_retrieval_strategy: RetrievalStrategy | None = None
    query_rewrite_enabled: bool | None = None
    document_ids: list[UUID] | None = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        return None if value is None else validate_non_blank(value)


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    title: str
    status: ConversationStatus
    default_retrieval_strategy: str
    query_rewrite_enabled: bool
    document_ids: list[UUID]
    last_message_at: datetime | None
    created_at: datetime
    updated_at: datetime
    latest_message_preview: str | None = None


class ConversationListResponse(BaseModel):
    items: list[ConversationResponse]
    total: int
    limit: int
    offset: int


class ConversationMessageResponse(BaseModel):
    id: UUID
    conversation_id: UUID
    role: MessageRole
    status: MessageStatus
    content: str
    standalone_query: str | None
    answer_request_id: UUID | None
    sequence_number: int
    model_name: str | None
    prompt_version: str | None
    error_code: str | None
    answer_status: str | None = None
    evidence_status: str | None = None
    citations: list[AnswerCitationResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ConversationMessageListResponse(BaseModel):
    items: list[ConversationMessageResponse]
    total: int
    limit: int
    offset: int


class ConversationDetailResponse(ConversationResponse):
    messages: list[ConversationMessageResponse]


class ConversationAskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    retrieval_strategy: RetrievalStrategy | None = None
    document_ids: list[UUID] | None = None
    rewrite_query: bool | None = None
    include_debug: bool = False
    idempotency_key: str | None = Field(
        default=None,
        min_length=8,
        max_length=100,
        pattern=r"^[A-Za-z0-9._:-]+$",
    )

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        return validate_non_blank(value)


class ConversationAskResponse(BaseModel):
    conversation: ConversationResponse
    user_message: ConversationMessageResponse
    assistant_message: ConversationMessageResponse
    original_question: str
    standalone_query: str
    context_used: bool
    answer_status: str
    answer: str
    claims: list[AnswerClaimResponse]
    citations: list[AnswerCitationResponse]
    evidence_status: str
    retrieval_strategy: str
    query_rewritten: bool
    context_resolution_method: str
    referenced_message_ids: list[UUID]
    latency: AnswerLatencyResponse
    debug: dict[str, object] | None = None
