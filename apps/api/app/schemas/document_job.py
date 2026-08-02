from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.document_processing_job import (
    ACTIVE_JOB_STATUSES,
    JobStatus,
    JobType,
)


class DocumentProcessingJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    document_id: UUID
    task_id: str | None = None
    job_type: JobType
    status: JobStatus
    current_stage: str
    progress_percent: int
    attempt_count: int
    max_attempts: int
    error_code: str | None = None
    safe_error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    last_heartbeat_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    @property
    def can_retry(self) -> bool:
        return self.status in (JobStatus.FAILED, JobStatus.CANCELLED)

    @property
    def can_cancel(self) -> bool:
        return self.status in ACTIVE_JOB_STATUSES


class ActiveDocumentJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    job_id: UUID
    document_id: UUID
    document_title: str
    status: JobStatus
    current_stage: str
    progress_percent: int
    started_at: datetime | None = None
    created_at: datetime


class DocumentJobListResponse(BaseModel):
    items: list[DocumentProcessingJobResponse]
    total: int
    limit: int
    offset: int


class ActiveDocumentJobListResponse(BaseModel):
    items: list[ActiveDocumentJobResponse]
    total: int
