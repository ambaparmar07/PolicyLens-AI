from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.retrieval.models import RetrievedChunk


class GroundedAnswerStatus(StrEnum):
    ANSWERED = "answered"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    CONFLICTING_EVIDENCE = "conflicting_evidence"


class ConfidenceLabel(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class GroundedClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: str = Field(pattern=r"^CL[1-9]\d*$")
    text: str = Field(min_length=1)
    citation_ids: list[str]
    answer_part_id: str | None = None


class GroundedAnswerOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: GroundedAnswerStatus
    answer: str
    claims: list[GroundedClaim]
    used_citation_ids: list[str]
    confidence_label: ConfidenceLabel
    conflict_summary: str | None = None


@dataclass(frozen=True, slots=True)
class CitationSource:
    citation_id: str
    chunk: RetrievedChunk


@dataclass(frozen=True, slots=True)
class EvidenceContext:
    formatted_context: str
    citation_map: dict[str, CitationSource]
    included_chunk_ids: list[UUID]
    excluded_chunk_ids: list[UUID]
    token_count: int
    truncated: bool
    truncation_reason: str | None
    injection_warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class ValidationResult:
    valid: bool
    errors: list[str]
    details: dict[str, Any] = field(default_factory=dict)
