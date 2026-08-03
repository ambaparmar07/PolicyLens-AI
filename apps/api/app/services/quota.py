from dataclasses import dataclass
from uuid import UUID

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ApplicationError
from app.models.document import Document, DocumentStatus
from app.models.document_processing_job import (
    ACTIVE_JOB_STATUSES,
    DocumentProcessingJob,
)

logger = structlog.get_logger(__name__)


class WorkspaceQuotaExceededError(ApplicationError):
    def __init__(self, resource: str, limit: int, current: int) -> None:
        super().__init__(
            code="workspace_quota_exceeded",
            message=(
                f"Workspace quota limit exceeded for resource '{resource}' "
                f"(limit: {limit}, current: {current})"
            ),
            status_code=429,
            details={"resource": resource, "limit": limit, "current": current},
        )


@dataclass(frozen=True, slots=True)
class WorkspaceQuotaLimits:
    max_documents: int = 1000
    max_storage_bytes: int = 5 * 1024 * 1024 * 1024  # 5 GB
    max_active_jobs: int = 10


class QuotaService:
    def __init__(
        self,
        session: AsyncSession,
        limits: WorkspaceQuotaLimits | None = None,
    ) -> None:
        self._session = session
        self._limits = limits or WorkspaceQuotaLimits()

    async def check_upload_quota(self, workspace_id: UUID, file_size_bytes: int = 0) -> None:
        doc_count = await self._session.scalar(
            select(func.count()).where(
                Document.workspace_id == workspace_id,
                Document.status != DocumentStatus.DELETED,
            )
        )
        if (doc_count or 0) >= self._limits.max_documents:
            logger.warning("quota_exceeded_documents", workspace_id=str(workspace_id))
            raise WorkspaceQuotaExceededError(
                resource="documents",
                limit=self._limits.max_documents,
                current=doc_count or 0,
            )

        active_jobs = await self._session.scalar(
            select(func.count()).where(
                DocumentProcessingJob.workspace_id == workspace_id,
                DocumentProcessingJob.status.in_(ACTIVE_JOB_STATUSES),
            )
        )
        if (active_jobs or 0) >= self._limits.max_active_jobs:
            logger.warning("quota_exceeded_active_jobs", workspace_id=str(workspace_id))
            raise WorkspaceQuotaExceededError(
                resource="active_jobs",
                limit=self._limits.max_active_jobs,
                current=active_jobs or 0,
            )
