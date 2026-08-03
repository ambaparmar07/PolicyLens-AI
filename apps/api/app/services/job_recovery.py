from datetime import UTC, datetime, timedelta
from typing import NamedTuple

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.document import DocumentStatus
from app.models.document_processing_job import (
    ACTIVE_JOB_STATUSES,
    DocumentProcessingJob,
    JobStatus,
)
from app.repositories.document import DocumentRepository
from app.repositories.document_dead_letter import DocumentDeadLetterRepository
from app.repositories.document_outbox import DocumentOutboxRepository
from app.repositories.document_processing_job import DocumentProcessingJobRepository
from app.services.audit import AuditService
from app.services.outbox_dispatcher import OutboxDispatcher

logger = structlog.get_logger(__name__)


class RecoveryResult(NamedTuple):
    stale_jobs_found: int
    jobs_retried: int
    jobs_failed: int


class JobRecoveryService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._jobs = DocumentProcessingJobRepository(session)
        self._documents = DocumentRepository(session)
        self._outbox = DocumentOutboxRepository(session)
        self._dead_letters = DocumentDeadLetterRepository(session)
        self._audit = AuditService(session, settings)
        self._dispatcher = OutboxDispatcher(session, settings)

    async def find_stale_jobs(
        self,
        stale_timeout_seconds: int = 600,
    ) -> list[DocumentProcessingJob]:
        threshold = datetime.now(UTC) - timedelta(seconds=stale_timeout_seconds)
        result = await self._session.execute(
            select(DocumentProcessingJob).where(
                DocumentProcessingJob.status.in_(ACTIVE_JOB_STATUSES),
                DocumentProcessingJob.last_heartbeat_at < threshold,
            )
        )
        if hasattr(result, "scalars"):
            raw_scalars = result.scalars
            scalars = raw_scalars() if callable(raw_scalars) else raw_scalars
            if hasattr(scalars, "__await__") and not isinstance(scalars, list):
                scalars = await scalars
            if isinstance(scalars, list):
                return scalars
            if hasattr(scalars, "all"):
                all_res = scalars.all()
                if hasattr(all_res, "__await__") and not isinstance(all_res, list):
                    all_res = await all_res
                return list(all_res)
            return list(scalars)
        return list(result)

    async def recover_stale_jobs(
        self,
        stale_timeout_seconds: int = 600,
        *,
        dry_run: bool = False,
    ) -> RecoveryResult:
        stale_jobs = await self.find_stale_jobs(stale_timeout_seconds)
        if not stale_jobs:
            return RecoveryResult(stale_jobs_found=0, jobs_retried=0, jobs_failed=0)

        retried_count = 0
        failed_count = 0

        for job in stale_jobs:
            logger.warning(
                "stale_job_detected",
                job_id=str(job.id),
                document_id=str(job.document_id),
                workspace_id=str(job.workspace_id),
                last_heartbeat=job.last_heartbeat_at.isoformat() if job.last_heartbeat_at else None,
                attempt_count=job.attempt_count,
            )

            if dry_run:
                if job.attempt_count < job.max_attempts:
                    retried_count += 1
                else:
                    failed_count += 1
                continue

            if job.attempt_count < job.max_attempts:
                # Retry job
                job.attempt_count += 1
                await self._jobs.update_status(
                    job,
                    JobStatus.RETRYING,
                    stage="retrying",
                    error_message="Worker heartbeat timed out. Scheduling recovery retry.",
                )

                outbox_event = await self._outbox.create(
                    workspace_id=job.workspace_id,
                    document_id=job.document_id,
                    job_id=job.id,
                    event_type="document.reprocess",
                    payload_json={
                        "workspace_id": str(job.workspace_id),
                        "document_id": str(job.document_id),
                        "job_id": str(job.id),
                        "processing_version": "v1",
                    },
                )

                await self._audit.record(
                    action="document_job.stale_recovery",
                    resource_type="document_job",
                    resource_id=job.id,
                    workspace_id=job.workspace_id,
                    outcome="retry",
                )

                await self._session.commit()

                if self._settings.background_jobs_enabled:
                    await self._dispatcher.dispatch(outbox_event)

                retried_count += 1
            else:
                # Mark Failed & Move to Dead Letter
                await self._jobs.update_status(
                    job,
                    JobStatus.FAILED,
                    stage="failed",
                    error_code="stale_heartbeat_timeout",
                    error_message=(
                        "Processing failed due to stale worker heartbeat "
                        "(max retries exceeded)."
                    ),
                )

                doc = await self._documents.get_by_id(job.document_id)
                if doc and doc.status not in (DocumentStatus.SEARCHABLE, DocumentStatus.DELETED):
                    await self._documents.update_status(
                        doc,
                        DocumentStatus.FAILED,
                        error_message="Document processing timed out.",
                    )

                await self._dead_letters.create(
                    workspace_id=job.workspace_id,
                    document_id=job.document_id,
                    job_id=job.id,
                    error_code="stale_heartbeat_timeout",
                    safe_error_message="Worker heartbeat timed out.",
                    attempt_count=job.attempt_count,
                    payload_json={
                        "workspace_id": str(job.workspace_id),
                        "document_id": str(job.document_id),
                        "job_id": str(job.id),
                    },
                )

                await self._audit.record(
                    action="document_job.stale_recovery",
                    resource_type="document_job",
                    resource_id=job.id,
                    workspace_id=job.workspace_id,
                    outcome="failed",
                )

                await self._session.commit()
                failed_count += 1

        return RecoveryResult(
            stale_jobs_found=len(stale_jobs),
            jobs_retried=retried_count,
            jobs_failed=failed_count,
        )
