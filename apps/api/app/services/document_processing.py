import asyncio
from pathlib import Path
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.chunking.structure import StructureAwareChunker
from app.chunking.tokenizer import RegexTokenCounter
from app.core.config import Settings
from app.core.exceptions import (
    ApplicationError,
    ChunkLimitError,
    DocumentCannotBeReprocessedError,
    ExtractedCharacterLimitError,
    ExtractionFailedError,
    StoredFileMissingError,
)
from app.extraction.base import DocumentExtractor
from app.extraction.markdown import MarkdownExtractor
from app.extraction.pdf import PDFExtractor
from app.extraction.text import PlainTextExtractor
from app.models.document import Document, DocumentStatus
from app.repositories.document import DocumentRepository
from app.repositories.document_chunk import DocumentChunkRepository
from app.services.document import DocumentService
from app.storage.base import FileStorage

logger = structlog.get_logger(__name__)


class DocumentProcessingService:
    def __init__(
        self,
        session: AsyncSession,
        storage: FileStorage,
        settings: Settings,
    ) -> None:
        self._session = session
        self._storage = storage
        self._settings = settings
        self._documents = DocumentRepository(session)
        self._chunks = DocumentChunkRepository(session)
        self._document_service = DocumentService(session, storage=storage)
        self._chunker = StructureAwareChunker(
            RegexTokenCounter(),
            target_tokens=settings.chunk_target_tokens,
            max_tokens=settings.chunk_max_tokens,
            overlap_tokens=settings.chunk_overlap_tokens,
            min_tokens=settings.chunk_min_tokens,
        )

    def _extractor(self, extension: str) -> DocumentExtractor:
        if extension == ".pdf":
            return PDFExtractor(
                max_pages=self._settings.max_pdf_pages,
                minimum_characters=self._settings.pdf_min_text_characters,
                minimum_per_page=self._settings.pdf_min_text_per_page,
            )
        if extension in {".md", ".markdown"}:
            return MarkdownExtractor()
        if extension == ".txt":
            return PlainTextExtractor()
        raise ExtractionFailedError

    async def process(self, workspace_id: UUID, document_id: UUID) -> Document:
        document = await self._document_service._get_for_workspace(
            workspace_id,
            document_id,
            include_deleted=True,
        )
        if document.status == DocumentStatus.DELETED or not document.storage_path:
            raise DocumentCannotBeReprocessedError
        if not self._storage.exists(document.storage_path):
            raise StoredFileMissingError

        await self._document_service.update_status(
            workspace_id,
            document_id,
            DocumentStatus.PROCESSING,
        )
        try:
            path = self._storage.open(document.storage_path)
            extractor = self._extractor(Path(document.original_filename).suffix.lower())
            extracted = await asyncio.to_thread(
                extractor.extract,
                path,
                title=document.title,
            )
            if extracted.character_count > self._settings.max_extracted_characters:
                raise ExtractedCharacterLimitError(self._settings.max_extracted_characters)
            source_type = Path(document.original_filename).suffix.lower().lstrip(".")
            chunks = self._chunker.chunk(extracted, source_type)
            if len(chunks) > self._settings.max_chunks_per_document:
                raise ChunkLimitError(self._settings.max_chunks_per_document)
            if not chunks:
                raise ExtractionFailedError
            await self._chunks.replace_document_chunks(
                document.id,
                workspace_id,
                chunks,
            )
            document.page_count = len(extracted.pages)
            document.chunk_count = len(chunks)
            document = await self._documents.update_status(
                document,
                DocumentStatus.READY,
            )
            await self._session.commit()
            return document
        except Exception as exception:
            await self._session.rollback()
            logger.exception(
                "document_processing_failed",
                workspace_id=str(workspace_id),
                document_id=str(document_id),
                exception_type=type(exception).__name__,
            )
            failed = await self._document_service._get_for_workspace(
                workspace_id,
                document_id,
                include_deleted=True,
            )
            if failed.status == DocumentStatus.PROCESSING:
                safe_message = (
                    exception.message
                    if isinstance(exception, ApplicationError)
                    else "Document processing failed"
                )
                await self._document_service.update_status(
                    workspace_id,
                    document_id,
                    DocumentStatus.FAILED,
                    error_message=safe_message,
                )
            if isinstance(exception, ApplicationError):
                raise
            raise ExtractionFailedError from exception
