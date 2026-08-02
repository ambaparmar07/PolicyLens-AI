from datetime import UTC, datetime

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.document_outbox import DocumentOutboxEvent, OutboxStatus
from app.repositories.document_outbox import DocumentOutboxRepository
from app.repositories.document_processing_job import DocumentProcessingJobRepository

logger = structlog.get_logger(__name__)


class OutboxDispatcher:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._outbox_repo = DocumentOutboxRepository(session)
        self._job_repo = DocumentProcessingJobRepository(session)

    async def dispatch(self, event: DocumentOutboxEvent) -> bool:
        if event.status == OutboxStatus.PUBLISHED:
            return True

        payload = event.payload_json
        workspace_id = str(payload.get("workspace_id", ""))
        document_id = str(payload.get("document_id", ""))
        job_id = str(payload.get("job_id", ""))
        processing_version = str(payload.get("processing_version", "v1"))

        try:
            from app.worker.tasks import process_and_index_document

            task = process_and_index_document.delay(
                workspace_id=workspace_id,
                document_id=document_id,
                job_id=job_id,
                processing_version=processing_version,
            )
            task_id = str(task.id)

            if event.job_id:
                job = await self._job_repo.get_by_id(event.job_id)
                if job:
                    job.task_id = task_id
                    await self._session.flush()

            await self._outbox_repo.mark_published(event)
            await self._session.commit()
            logger.info(
                "outbox_event_published",
                event_id=str(event.id),
                job_id=job_id,
                task_id=task_id,
            )
            return True
        except Exception as exc:
            logger.warning(
                "outbox_event_publish_failed",
                event_id=str(event.id),
                job_id=job_id,
                reason=type(exc).__name__,
            )
            try:
                await self._outbox_repo.mark_failed(event, str(exc))
                await self._session.commit()
            except Exception:
                await self._session.rollback()
            return False

    async def dispatch_pending(self, limit: int = 100) -> int:
        events = await self._outbox_repo.list_pending(limit=limit)
        published_count = 0
        for event in events:
            if await self.dispatch(event):
                published_count += 1
        return published_count
