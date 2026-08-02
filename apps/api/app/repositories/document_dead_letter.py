from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document_dead_letter import DocumentDeadLetter


class DocumentDeadLetterRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        workspace_id: UUID,
        document_id: UUID,
        error_code: str,
        safe_error_message: str,
        *,
        job_id: UUID | None = None,
        outbox_event_id: UUID | None = None,
        event_type: str = "document.failed",
        stack_summary: str | None = None,
        attempt_count: int = 1,
        payload_json: dict[str, Any] | None = None,
    ) -> DocumentDeadLetter:
        dead_letter = DocumentDeadLetter(
            workspace_id=workspace_id,
            document_id=document_id,
            job_id=job_id,
            outbox_event_id=outbox_event_id,
            event_type=event_type,
            error_code=error_code,
            safe_error_message=safe_error_message,
            stack_summary=stack_summary,
            attempt_count=attempt_count,
            payload_json=payload_json or {},
        )
        self._session.add(dead_letter)
        await self._session.flush()
        return dead_letter

    async def list_by_workspace(
        self,
        workspace_id: UUID,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[DocumentDeadLetter], int]:
        query = select(DocumentDeadLetter).where(DocumentDeadLetter.workspace_id == workspace_id)
        count_query = select(func.count()).select_from(query.subquery())
        total = await self._session.scalar(count_query)

        query = query.order_by(DocumentDeadLetter.created_at.desc()).limit(limit).offset(offset)
        result = await self._session.execute(query)
        return list(result.scalars()), total or 0

    async def count_total(self) -> int:
        return (await self._session.scalar(select(func.count(DocumentDeadLetter.id)))) or 0
