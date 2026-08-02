from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ChunkNotFoundError, DocumentChunkMismatchError
from app.models.document_chunk import DocumentChunk
from app.repositories.document_chunk import DocumentChunkRepository
from app.services.document import DocumentService


class DocumentChunkService:
    def __init__(self, session: AsyncSession) -> None:
        self._documents = DocumentService(session)
        self._chunks = DocumentChunkRepository(session)

    async def list(
        self,
        workspace_id: UUID,
        document_id: UUID,
        *,
        limit: int,
        offset: int,
    ) -> tuple[list[DocumentChunk], int]:
        await self._documents.get(workspace_id, document_id)
        return await self._chunks.list_by_document(
            document_id,
            limit=limit,
            offset=offset,
        )

    async def get(
        self,
        workspace_id: UUID,
        document_id: UUID,
        chunk_id: UUID,
    ) -> DocumentChunk:
        await self._documents.get(workspace_id, document_id)
        chunk = await self._chunks.get_by_id(chunk_id)
        if chunk is None:
            raise ChunkNotFoundError
        if chunk.document_id != document_id or chunk.workspace_id != workspace_id:
            raise DocumentChunkMismatchError
        return chunk
