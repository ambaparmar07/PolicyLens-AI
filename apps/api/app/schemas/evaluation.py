from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.evaluation import EvaluationRunStatus


class EvaluationRunCreate(BaseModel):
    workspace_id: UUID
    suite: str = Field(default="full", pattern=r"^(retrieval|answers|conversations|security|full)$")
    baseline_run_id: UUID | None = None
    fail_on_threshold: bool = True
    deterministic_only: bool = True


class EvaluationExampleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    example_id: str
    category: str
    status: str
    expected_json: dict[str, Any]
    actual_json: dict[str, Any]
    metrics_json: dict[str, Any]
    failures_json: list[str]
    error_code: str | None
    latency_ms: float
    created_at: datetime


class EvaluationRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    run_type: str
    git_commit: str | None
    git_branch: str | None
    dataset_version: str
    threshold_version: str
    prompt_versions_json: dict[str, Any]
    model_versions_json: dict[str, Any]
    configuration_json: dict[str, Any]
    status: EvaluationRunStatus
    started_at: datetime | None
    completed_at: datetime | None
    total_examples: int
    passed_examples: int
    failed_examples: int
    summary_metrics_json: dict[str, Any]
    threshold_results_json: list[dict[str, Any]]
    baseline_comparison_json: dict[str, Any]
    baseline_run_id: UUID | None
    is_baseline: bool
    error_code: str | None
    created_at: datetime


class EvaluationRunDetailResponse(EvaluationRunResponse):
    examples: list[EvaluationExampleResponse] = Field(default_factory=list)


class EvaluationRunListResponse(BaseModel):
    items: list[EvaluationRunResponse]
    total: int
    limit: int
    offset: int
