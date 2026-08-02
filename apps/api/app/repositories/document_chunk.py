from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.chunking.models import GeneratedChunk
from app.models.document_chunk import ChunkIndexStatus, DocumentChunk


class DocumentChunkRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def bulk_create(
        self,
        document_id: UUID,
        workspace_id: UUID,
        chunks: list[GeneratedChunk],
    ) -> list[DocumentChunk]:
        records = [
            DocumentChunk(
                document_id=document_id,
                workspace_id=workspace_id,
                chunk_index=chunk.chunk_index,
                text=chunk.text,
                token_count=chunk.token_count,
                character_count=chunk.character_count,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                section_title=chunk.section_title,
                source_type=chunk.source_type,
                content_hash=chunk.content_hash,
                metadata_json=chunk.metadata,
            )
            for chunk in chunks
        ]
        self._session.add_all(records)
        await self._session.flush()
        return records

    async def get_by_id(self, chunk_id: UUID) -> DocumentChunk | None:
        return await self._session.get(DocumentChunk, chunk_id)

    async def list_by_document(
        self,
        document_id: UUID,
        *,
        limit: int,
        offset: int,
    ) -> tuple[list[DocumentChunk], int]:
        result = await self._session.execute(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index)
            .limit(limit)
            .offset(offset)
        )
        total = await self._session.scalar(
            select(func.count())
            .select_from(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
        )
        return list(result.scalars()), total or 0

    async def count_by_document(self, document_id: UUID) -> int:
        return (
            await self._session.scalar(
                select(func.count())
                .select_from(DocumentChunk)
                .where(DocumentChunk.document_id == document_id)
            )
            or 0
        )

    async def all_by_document(self, document_id: UUID) -> list[DocumentChunk]:
        result = await self._session.execute(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index)
        )
        return list(result.scalars())

    async def index_status_counts(
        self,
        document_id: UUID,
    ) -> dict[ChunkIndexStatus, int]:
        result = await self._session.execute(
            select(DocumentChunk.index_status, func.count())
            .where(DocumentChunk.document_id == document_id)
            .group_by(DocumentChunk.index_status)
        )
        return {status: count for status, count in result.all()}

    async def delete_by_document(self, document_id: UUID) -> None:
        await self._session.execute(
            delete(DocumentChunk).where(DocumentChunk.document_id == document_id)
        )

    async def replace_document_chunks(
        self,
        document_id: UUID,
        workspace_id: UUID,
        chunks: list[GeneratedChunk],
    ) -> list[DocumentChunk]:
        await self.delete_by_document(document_id)
        return await self.bulk_create(document_id, workspace_id, chunks)
