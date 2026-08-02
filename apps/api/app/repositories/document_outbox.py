from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document_outbox import DocumentOutboxEvent, OutboxStatus


class DocumentOutboxRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        workspace_id: UUID,
        document_id: UUID,
        job_id: UUID,
        event_type: str,
        payload_json: dict[str, Any],
    ) -> DocumentOutboxEvent:
        event = DocumentOutboxEvent(
            workspace_id=workspace_id,
            document_id=document_id,
            job_id=job_id,
            event_type=event_type,
            payload_json=payload_json,
            status=OutboxStatus.PENDING,
        )
        self._session.add(event)
        await self._session.flush()
        return event

    async def list_pending(self, *, limit: int = 100) -> list[DocumentOutboxEvent]:
        result = await self._session.execute(
            select(DocumentOutboxEvent)
            .where(DocumentOutboxEvent.status == OutboxStatus.PENDING)
            .order_by(DocumentOutboxEvent.created_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        return list(result.scalars())


    async def mark_published(self, event: DocumentOutboxEvent) -> DocumentOutboxEvent:
        event.status = OutboxStatus.PUBLISHED
        event.published_at = datetime.now(UTC)
        event.error_message = None
        await self._session.flush()
        return event

    async def mark_failed(
        self,
        event: DocumentOutboxEvent,
        error_message: str,
        max_retries: int = 5,
    ) -> DocumentOutboxEvent:
        event.retry_count += 1
        event.error_message = error_message
        if event.retry_count >= max_retries:
            event.status = OutboxStatus.FAILED
        else:
            event.status = OutboxStatus.PENDING
        await self._session.flush()
        return event

