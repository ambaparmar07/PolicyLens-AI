from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import (
    ApplicationError,
    DocumentHasNoChunksError,
    DocumentNotReadyForIndexingError,
    IndexingFailedError,
)
from app.embeddings.base import EmbeddingProvider
from app.embeddings.batching import embed_in_batches
from app.embeddings.input import (
    embedding_input_hash,
    needs_embedding,
    prepare_embedding_input,
)
from app.models.document import DocumentStatus
from app.models.document_chunk import ChunkIndexStatus, DocumentChunk
from app.repositories.document_chunk import DocumentChunkRepository
from app.services.document import DocumentService
from app.vectorstore.models import VectorChunk
from app.vectorstore.weaviate import WeaviateRepository

logger = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class IndexingResult:
    document_id: UUID
    total_chunks: int
    skipped_chunks: int
    embedded_chunks: int
    indexed_chunks: int
    failed_chunks: int
    embedding_model: str
    embedding_dimensions: int


class DocumentIndexingService:
    def __init__(
        self,
        session: AsyncSession,
        provider: EmbeddingProvider,
        vector_store: WeaviateRepository,
        settings: Settings,
    ) -> None:
        self._session = session
        self._provider = provider
        self._vectors = vector_store
        self._settings = settings
        self._chunks = DocumentChunkRepository(session)

    async def index(
        self,
        workspace_id: UUID,
        document_id: UUID,
        *,
        force: bool = False,
    ) -> IndexingResult:
        document = await DocumentService(self._session).get(workspace_id, document_id)
        if document.status is not DocumentStatus.READY:
            raise DocumentNotReadyForIndexingError
        chunks = await self._chunks.all_by_document(document.id)
        if not chunks:
            raise DocumentHasNoChunksError
        await self._vectors.ensure_collection()
        hashes = {
            chunk.id: embedding_input_hash(
                chunk,
                model_name=self._provider.model_name,
                dimensions=self._provider.dimensions,
                template_version=self._settings.embedding_input_template_version,
            )
            for chunk in chunks
        }
        stale = [chunk for chunk in chunks if needs_embedding(chunk, hashes[chunk.id], force=force)]
        if not stale:
            return self._result(document.id, len(chunks), len(chunks), 0, 0, 0)

        for chunk in stale:
            chunk.index_status = ChunkIndexStatus.EMBEDDING
            chunk.embedding_input_hash = hashes[chunk.id]
            chunk.embedding_model = self._provider.model_name
            chunk.embedding_dimensions = self._provider.dimensions
            chunk.index_error = None
        await self._session.commit()
        for chunk in stale:
            await self._session.refresh(chunk)

        try:
            inputs = [
                prepare_embedding_input(
                    document,
                    chunk,
                    max_tokens=self._settings.embedding_max_input_tokens,
                )
                for chunk in stale
            ]
            vectors = await embed_in_batches(self._provider, inputs)
            objects = [
                self._vector_object(document, chunk, vector)
                for chunk, vector in zip(stale, vectors, strict=True)
            ]
            await self._vectors.bulk_upsert(objects)
            now = datetime.now(UTC)
            for chunk in stale:
                chunk.index_status = ChunkIndexStatus.INDEXED
                chunk.embedded_at = now
                chunk.indexed_at = now
                chunk.index_error = None
            await self._session.commit()
        except Exception as exc:
            await self._session.rollback()
            for chunk in stale:
                chunk.index_status = ChunkIndexStatus.FAILED
                chunk.index_error = "Indexing failed"
            await self._session.commit()
            logger.exception(
                "document_indexing_failed",
                workspace_id=str(workspace_id),
                document_id=str(document_id),
            )
            if isinstance(exc, ApplicationError):
                raise
            raise IndexingFailedError from exc
        return self._result(
            document.id,
            len(chunks),
            len(chunks) - len(stale),
            len(stale),
            len(stale),
            0,
        )

    async def status(self, workspace_id: UUID, document_id: UUID) -> dict[str, object]:
        await DocumentService(self._session).get(workspace_id, document_id)
        chunks = await self._chunks.all_by_document(document_id)
        counts = await self._chunks.index_status_counts(document_id)
        indexed = [chunk for chunk in chunks if chunk.indexed_at]
        models = {chunk.embedding_model for chunk in indexed if chunk.embedding_model}
        dimensions = {chunk.embedding_dimensions for chunk in indexed if chunk.embedding_dimensions}
        return {
            "document_id": document_id,
            "total_chunks": len(chunks),
            "pending_chunks": counts.get(ChunkIndexStatus.PENDING, 0),
            "embedding_chunks": counts.get(ChunkIndexStatus.EMBEDDING, 0),
            "indexed_chunks": counts.get(ChunkIndexStatus.INDEXED, 0),
            "failed_chunks": counts.get(ChunkIndexStatus.FAILED, 0),
            "embedding_model": next(iter(models)) if len(models) == 1 else None,
            "embedding_dimensions": next(iter(dimensions)) if len(dimensions) == 1 else None,
            "last_indexed_at": max((chunk.indexed_at for chunk in indexed), default=None),
            "ready_for_search": bool(chunks)
            and counts.get(ChunkIndexStatus.INDEXED, 0) == len(chunks),
        }

    async def close(self) -> None:
        await self._vectors.close()

    def _vector_object(
        self,
        document: object,
        chunk: DocumentChunk,
        vector: list[float],
    ) -> VectorChunk:
        return VectorChunk(
            chunk_id=chunk.id,
            document_id=chunk.document_id,
            workspace_id=chunk.workspace_id,
            document_title=document.title,
            original_filename=document.original_filename,
            text=chunk.text,
            section_title=chunk.section_title,
            page_start=chunk.page_start,
            page_end=chunk.page_end,
            chunk_index=chunk.chunk_index,
            token_count=chunk.token_count,
            character_count=chunk.character_count,
            source_type=chunk.source_type,
            content_hash=chunk.content_hash,
            embedding_model=self._provider.model_name,
            embedding_version=self._settings.embedding_input_template_version,
            created_at=chunk.created_at,
            updated_at=chunk.updated_at,
            vector=vector,
        )

    def _result(
        self,
        document_id: UUID,
        total: int,
        skipped: int,
        embedded: int,
        indexed: int,
        failed: int,
    ) -> IndexingResult:
        return IndexingResult(
            document_id=document_id,
            total_chunks=total,
            skipped_chunks=skipped,
            embedded_chunks=embedded,
            indexed_chunks=indexed,
            failed_chunks=failed,
            embedding_model=self._provider.model_name,
            embedding_dimensions=self._provider.dimensions,
        )
