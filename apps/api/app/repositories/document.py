from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document, DocumentStatus


class DocumentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, workspace_id: UUID, values: dict[str, object]) -> Document:
        document = Document(workspace_id=workspace_id, **values)
        self._session.add(document)
        await self._session.flush()
        await self._session.refresh(document)
        return document

    async def get_by_id(
        self,
        document_id: UUID,
        *,
        include_deleted: bool = False,
    ) -> Document | None:
        statement = select(Document).where(Document.id == document_id)
        if not include_deleted:
            statement = statement.where(Document.status != DocumentStatus.DELETED)
        result = await self._session.execute(statement)
        return result.scalar_one_or_none()

    async def list_by_workspace(
        self,
        workspace_id: UUID,
        *,
        limit: int,
        offset: int,
        status: DocumentStatus | None = None,
        search: str | None = None,
        sort_by: str = "created_at",
        order: str = "desc",
    ) -> tuple[list[Document], int]:
        filters = [
            Document.workspace_id == workspace_id,
            Document.status != DocumentStatus.DELETED,
        ]
        if status is not None:
            filters.append(Document.status == status)
        if search:
            pattern = f"%{search}%"
            filters.append(
                or_(
                    Document.title.ilike(pattern),
                    Document.original_filename.ilike(pattern),
                )
            )
        sort_column_map = {
            "title": Document.title,
            "file_size_bytes": Document.file_size_bytes,
            "status": Document.status,
            "created_at": Document.created_at,
        }
        column = sort_column_map.get(sort_by, Document.created_at)
        order_clause = column.asc() if order.lower() == "asc" else column.desc()
        statement = select(Document).where(*filters)
        result = await self._session.execute(
            statement.order_by(order_clause, Document.id.desc()).limit(limit).offset(offset)
        )
        total = await self._session.scalar(
            select(func.count()).select_from(Document).where(*filters)
        )
        return list(result.scalars()), total or 0

    async def update(self, document: Document, values: dict[str, object]) -> Document:
        for field, value in values.items():
            setattr(document, field, value)
        await self._session.flush()
        await self._session.refresh(document)
        return document

    async def update_status(
        self,
        document: Document,
        status: DocumentStatus,
        *,
        error_message: str | None = None,
    ) -> Document:
        now = datetime.now(UTC)
        document.status = status
        if status == DocumentStatus.PROCESSING:
            document.processing_started_at = now
            document.processing_completed_at = None
            document.error_message = None
        elif status in {DocumentStatus.READY, DocumentStatus.FAILED}:
            document.processing_completed_at = now
            document.error_message = error_message if status == DocumentStatus.FAILED else None
        await self._session.flush()
        await self._session.refresh(document)
        return document

    async def find_by_checksum(
        self,
        workspace_id: UUID,
        checksum: str,
        *,
        exclude_document_id: UUID | None = None,
    ) -> Document | None:
        statement = select(Document).where(
            Document.workspace_id == workspace_id,
            Document.checksum == checksum,
            Document.status != DocumentStatus.DELETED,
        )
        if exclude_document_id is not None:
            statement = statement.where(Document.id != exclude_document_id)
        result = await self._session.execute(statement)
        return result.scalar_one_or_none()

    async def soft_delete(self, document: Document) -> Document:
        return await self.update_status(document, DocumentStatus.DELETED)
