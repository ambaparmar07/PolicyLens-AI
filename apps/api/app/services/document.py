from pathlib import Path
from uuid import UUID

import structlog
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    ApplicationError,
    DocumentNotFoundError,
    DuplicateDocumentChecksumError,
    WorkspaceDocumentMismatchError,
    WorkspaceNotFoundError,
)
from app.models.document import Document, DocumentStatus
from app.repositories.document import DocumentRepository
from app.repositories.document_chunk import DocumentChunkRepository
from app.repositories.workspace import WorkspaceRepository
from app.schemas.document import DocumentCreate, DocumentUpdate
from app.services.status_transitions import validate_status_transition
from app.storage.base import FileStorage
from app.vectorstore.weaviate import WeaviateRepository

logger = structlog.get_logger(__name__)


class DocumentService:
    def __init__(
        self,
        session: AsyncSession,
        storage: FileStorage | None = None,
        vector_store: WeaviateRepository | None = None,
    ) -> None:
        self._session = session
        self._storage = storage
        self._vector_store = vector_store
        self._repository = DocumentRepository(session)
        self._chunks = DocumentChunkRepository(session)
        self._workspace_repository = WorkspaceRepository(session)

    async def _ensure_workspace(self, workspace_id: UUID) -> None:
        if await self._workspace_repository.get_by_id(workspace_id) is None:
            raise WorkspaceNotFoundError

    async def _get_for_workspace(
        self,
        workspace_id: UUID,
        document_id: UUID,
        *,
        include_deleted: bool = False,
    ) -> Document:
        document = await self._repository.get_by_id(
            document_id,
            include_deleted=include_deleted,
        )
        if document is None:
            raise DocumentNotFoundError
        if document.workspace_id != workspace_id:
            raise WorkspaceDocumentMismatchError
        return document

    async def _ensure_unique_checksum(
        self,
        workspace_id: UUID,
        checksum: str | None,
        *,
        exclude_document_id: UUID | None = None,
    ) -> None:
        if checksum and await self._repository.find_by_checksum(
            workspace_id,
            checksum,
            exclude_document_id=exclude_document_id,
        ):
            raise DuplicateDocumentChecksumError

    async def create(
        self,
        workspace_id: UUID,
        payload: DocumentCreate,
        *,
        created_by_user_id: UUID | None = None,
    ) -> Document:
        await self._ensure_workspace(workspace_id)
        await self._ensure_unique_checksum(workspace_id, payload.checksum)
        try:
            document = await self._repository.create(
                workspace_id,
                {**payload.model_dump(), "created_by_user_id": created_by_user_id},
            )
            await self._session.commit()
            return document
        except IntegrityError as exception:
            await self._session.rollback()
            raise DuplicateDocumentChecksumError from exception

    async def get(self, workspace_id: UUID, document_id: UUID) -> Document:
        await self._ensure_workspace(workspace_id)
        return await self._get_for_workspace(workspace_id, document_id)

    async def get_download_file(
        self,
        workspace_id: UUID,
        document_id: UUID,
    ) -> tuple[Document, Path]:
        await self._ensure_workspace(workspace_id)
        document = await self._get_for_workspace(workspace_id, document_id)
        if not document.storage_path or not self._storage:
            from app.core.exceptions import StoredFileMissingError

            raise StoredFileMissingError
        if not self._storage.exists(document.storage_path):
            from app.core.exceptions import StoredFileMissingError

            raise StoredFileMissingError
        full_path = self._storage.open(document.storage_path)
        return document, full_path

    async def list(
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
        await self._ensure_workspace(workspace_id)
        return await self._repository.list_by_workspace(
            workspace_id,
            limit=limit,
            offset=offset,
            status=status,
            search=search,
            sort_by=sort_by,
            order=order,
        )

    async def update(
        self,
        workspace_id: UUID,
        document_id: UUID,
        payload: DocumentUpdate,
    ) -> Document:
        document = await self._get_for_workspace(workspace_id, document_id)
        values = payload.model_dump(exclude_unset=True)
        if not values:
            return document
        checksum = values.get("checksum")
        if isinstance(checksum, str):
            await self._ensure_unique_checksum(
                workspace_id,
                checksum,
                exclude_document_id=document_id,
            )
        try:
            document = await self._repository.update(document, values)
            await self._session.commit()
            return document
        except IntegrityError as exception:
            await self._session.rollback()
            raise DuplicateDocumentChecksumError from exception

    async def update_status(
        self,
        workspace_id: UUID,
        document_id: UUID,
        status: DocumentStatus,
        *,
        error_message: str | None = None,
    ) -> Document:
        document = await self._get_for_workspace(
            workspace_id,
            document_id,
            include_deleted=True,
        )
        validate_status_transition(document.status, status)
        document = await self._repository.update_status(
            document,
            status,
            error_message=error_message,
        )
        await self._session.commit()
        return document

    async def soft_delete(self, workspace_id: UUID, document_id: UUID) -> None:
        document = await self._get_for_workspace(workspace_id, document_id)
        validate_status_transition(document.status, DocumentStatus.DELETED)
        storage_path = document.storage_path
        if self._vector_store:
            try:
                await self._vector_store.delete_document(document.id)
            except ApplicationError:
                logger.warning(
                    "vector_cleanup_failed",
                    workspace_id=str(workspace_id),
                    document_id=str(document_id),
                )
        await self._chunks.delete_by_document(document.id)
        await self._repository.soft_delete(document)
        await self._session.commit()
        if storage_path and self._storage:
            try:
                await self._storage.delete(storage_path)
            except OSError:
                logger.exception(
                    "stored_file_cleanup_failed",
                    workspace_id=str(workspace_id),
                    document_id=str(document_id),
                )
