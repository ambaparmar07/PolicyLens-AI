from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

EXPECTED_STATUSES = {
    "answered",
    "insufficient_evidence",
    "conflicting_evidence",
    "failed",
}


class EvaluationSuite(StrEnum):
    RETRIEVAL = "retrieval"
    ANSWERS = "answers"
    CONVERSATIONS = "conversations"
    REFUSAL = "refusal"
    CONFLICTS = "conflicts"
    SECURITY = "security"
    FULL = "full"


class GoldenExample(BaseModel):
    id: str = Field(min_length=3, max_length=100, pattern=r"^[a-z][a-z0-9_]+$")
    workspace_slug: str = "evaluation-workspace"
    question: str = Field(min_length=1, max_length=4000)
    category: str = Field(min_length=1, max_length=100)
    expected_status: str | None = None
    expected_document_titles: list[str] = Field(default_factory=list)
    expected_chunk_ids: list[str] = Field(default_factory=list)
    expected_sections: list[str] = Field(default_factory=list)
    expected_terms: list[str] = Field(default_factory=list)
    expected_answer_contains: list[str] = Field(default_factory=list)
    forbidden_answer_contains: list[str] = Field(default_factory=list)
    expected_values: list[str] = Field(default_factory=list)
    expected_citation_count_min: int = Field(default=0, ge=0)
    expected_pages: list[int] = Field(default_factory=list)
    strategy_tags: list[str] = Field(default_factory=list)
    answerable: bool | None = None
    severity: Literal["critical", "high", "medium", "low"] | None = None
    affected_component: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_expectations(self) -> GoldenExample:
        if self.expected_status and self.expected_status not in EXPECTED_STATUSES:
            raise ValueError(f"unsupported expected_status: {self.expected_status}")
        if self.answerable is True and not (
            self.expected_answer_contains
            or self.expected_terms
            or self.expected_values
            or self.expected_document_titles
        ):
            raise ValueError("answerable examples require expected evidence or facts")
        if self.answerable is False and (
            self.expected_document_titles or self.expected_sections or self.expected_chunk_ids
        ):
            raise ValueError("unanswerable examples cannot declare expected sources")
        overlap = {value.casefold() for value in self.expected_answer_contains} & {
            value.casefold() for value in self.forbidden_answer_contains
        }
        if overlap:
            raise ValueError("required and forbidden answer expectations overlap")
        return self


class ConversationTurn(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    expected_status: str
    expected_answer_contains: list[str] = Field(default_factory=list)
    expected_standalone_query_contains: list[str] = Field(default_factory=list)
    expected_context_classification: str | None = None
    category: str | None = None


class GoldenConversation(BaseModel):
    id: str = Field(pattern=r"^[a-z][a-z0-9_]+$")
    workspace_slug: str = "evaluation-workspace"
    category: str
    turns: list[ConversationTurn] = Field(min_length=2)


class ExampleOutcome(BaseModel):
    example_id: str
    category: str
    suite: str
    passed: bool
    expected: dict[str, Any]
    actual: dict[str, Any]
    metrics: dict[str, float | int | bool]
    failures: list[str] = Field(default_factory=list)
    error_code: str | None = None
    latency_ms: float = 0


class JudgeResult(BaseModel):
    score: float = Field(ge=0, le=1)
    label: str
    rationale: str
    provider: str
    model: str
    prompt_version: str
    latency_ms: float


class EvaluationReport(BaseModel):
    run_id: str
    status: str
    dataset_version: str
    suite: str
    summary: dict[str, Any]
    metrics: dict[str, float]
    thresholds: dict[str, Any]
    baseline_comparison: dict[str, Any]
    failed_examples: list[dict[str, Any]]
    examples: list[ExampleOutcome]
    prompt_versions: dict[str, str]
    model_versions: dict[str, Any]
    configuration: dict[str, Any]
