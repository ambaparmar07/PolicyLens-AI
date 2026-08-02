from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document_processing_job import (
    ACTIVE_JOB_STATUSES,
    DocumentProcessingJob,
    JobStatus,
    JobType,
)
from app.services.status_transitions import validate_job_status_transition


class DocumentProcessingJobRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, values: dict[str, Any]) -> DocumentProcessingJob:
        job = DocumentProcessingJob(**values)
        self._session.add(job)
        await self._session.flush()
        return job

    async def get_by_id(self, job_id: UUID) -> DocumentProcessingJob | None:
        return await self._session.get(DocumentProcessingJob, job_id)

    async def get_active_for_document(
        self,
        document_id: UUID,
    ) -> DocumentProcessingJob | None:
        result = await self._session.execute(
            select(DocumentProcessingJob)
            .where(
                DocumentProcessingJob.document_id == document_id,
                DocumentProcessingJob.status.in_(ACTIVE_JOB_STATUSES),
            )
            .order_by(DocumentProcessingJob.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def list_by_workspace(
        self,
        workspace_id: UUID,
        *,
        limit: int = 20,
        offset: int = 0,
        status: JobStatus | None = None,
    ) -> tuple[list[DocumentProcessingJob], int]:
        query = select(DocumentProcessingJob).where(
            DocumentProcessingJob.workspace_id == workspace_id
        )
        if status:
            query = query.where(DocumentProcessingJob.status == status)

        count_query = select(func.count()).select_from(query.subquery())
        total = await self._session.scalar(count_query)

        query = query.order_by(DocumentProcessingJob.created_at.desc()).limit(limit).offset(offset)
        result = await self._session.execute(query)
        return list(result.scalars()), total or 0

    async def list_active_by_workspace(
        self,
        workspace_id: UUID,
    ) -> list[DocumentProcessingJob]:
        result = await self._session.execute(
            select(DocumentProcessingJob)
            .where(
                DocumentProcessingJob.workspace_id == workspace_id,
                DocumentProcessingJob.status.in_(ACTIVE_JOB_STATUSES),
            )
            .order_by(DocumentProcessingJob.created_at.desc())
        )
        return list(result.scalars())

    async def list_by_document(
        self,
        document_id: UUID,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[DocumentProcessingJob], int]:
        query = select(DocumentProcessingJob).where(
            DocumentProcessingJob.document_id == document_id
        )
        count_query = select(func.count()).select_from(query.subquery())
        total = await self._session.scalar(count_query)

        query = query.order_by(DocumentProcessingJob.created_at.desc()).limit(limit).offset(offset)
        result = await self._session.execute(query)
        return list(result.scalars()), total or 0

    async def update_status(
        self,
        job: DocumentProcessingJob,
        status: JobStatus,
        *,
        stage: str | None = None,
        progress: int | None = None,
        error_code: str | None = None,
        error_message: str | None = None,
        task_id: str | None = None,
    ) -> DocumentProcessingJob:
        validate_job_status_transition(job.status, status)
        now = datetime.now(UTC)
        job.status = status
        job.last_heartbeat_at = now
        if stage:
            job.current_stage = stage
        if progress is not None:
            job.progress_percent = max(0, min(100, progress))
        if error_code is not None:
            job.error_code = error_code
        if error_message is not None:
            job.safe_error_message = error_message
        if task_id is not None:
            job.task_id = task_id
        if status in (JobStatus.VALIDATING, JobStatus.EXTRACTING) and job.started_at is None:
            job.started_at = now
        if status in (JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED):
            job.completed_at = now
        await self._session.flush()
        return job

    async def update_heartbeat(
        self,
        job: DocumentProcessingJob,
        *,
        progress: int | None = None,
        stage: str | None = None,
    ) -> DocumentProcessingJob:
        job.last_heartbeat_at = datetime.now(UTC)
        if progress is not None:
            job.progress_percent = max(0, min(100, progress))
        if stage:
            job.current_stage = stage
        await self._session.flush()
        return job
