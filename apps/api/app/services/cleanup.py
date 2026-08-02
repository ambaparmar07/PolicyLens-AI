from datetime import UTC, datetime, timedelta
from typing import NamedTuple

import structlog
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document_dead_letter import DocumentDeadLetter
from app.models.document_outbox import DocumentOutboxEvent, OutboxStatus
from app.models.document_processing_job import DocumentProcessingJob, JobStatus

logger = structlog.get_logger(__name__)


class CleanupResult(NamedTuple):
    outbox_events_purged: int
    cancelled_jobs_purged: int
    dead_letters_purged: int


class CleanupService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def purge_completed_outbox_events(self, retention_days: int = 7) -> int:
        threshold = datetime.now(UTC) - timedelta(days=retention_days)
        result = await self._session.execute(
            delete(DocumentOutboxEvent).where(
                DocumentOutboxEvent.status == OutboxStatus.PUBLISHED,
                DocumentOutboxEvent.created_at < threshold,
            )
        )
        count = getattr(result, "rowcount", 0) or 0
        await self._session.commit()
        return count

    async def cleanup_cancelled_jobs(self, retention_days: int = 14) -> int:
        threshold = datetime.now(UTC) - timedelta(days=retention_days)
        result = await self._session.execute(
            delete(DocumentProcessingJob).where(
                DocumentProcessingJob.status == JobStatus.CANCELLED,
                DocumentProcessingJob.created_at < threshold,
            )
        )
        count = getattr(result, "rowcount", 0) or 0
        await self._session.commit()
        return count

    async def cleanup_dead_letters(self, retention_days: int = 30) -> int:
        threshold = datetime.now(UTC) - timedelta(days=retention_days)
        result = await self._session.execute(
            delete(DocumentDeadLetter).where(DocumentDeadLetter.created_at < threshold)
        )
        count = getattr(result, "rowcount", 0) or 0
        await self._session.commit()
        return count

    async def run_all(
        self,
        *,
        outbox_days: int = 7,
        cancelled_job_days: int = 14,
        dead_letter_days: int = 30,
    ) -> CleanupResult:
        p_outbox = await self.purge_completed_outbox_events(outbox_days)
        p_jobs = await self.cleanup_cancelled_jobs(cancelled_job_days)
        p_dead = await self.cleanup_dead_letters(dead_letter_days)
        return CleanupResult(
            outbox_events_purged=p_outbox,
            cancelled_jobs_purged=p_jobs,
            dead_letters_purged=p_dead,
        )
