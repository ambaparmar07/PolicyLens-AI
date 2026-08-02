from dataclasses import dataclass, field
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.conversation import ConversationMessage


class ContextClassification(StrEnum):
    STANDALONE = "standalone"
    CONTEXTUAL = "contextual"
    AMBIGUOUS = "ambiguous"


class ResolutionConfidence(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class QueryResolutionOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requires_context: bool
    standalone_query: str = Field(min_length=1)
    referenced_message_ids: list[UUID]
    resolution_method: str
    confidence_label: ResolutionConfidence
    context_classification: ContextClassification

    @field_validator("standalone_query")
    @classmethod
    def normalize_query(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("standalone query must not be blank")
        return normalized


@dataclass(frozen=True, slots=True)
class SelectedHistory:
    messages: list[ConversationMessage]
    selected_message_ids: list[UUID]
    excluded_message_ids: list[UUID]
    token_count: int
    truncated: bool
    formatted_context: str = field(default="")
