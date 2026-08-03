import asyncio
import random
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.chunking.structure import StructureAwareChunker
from app.chunking.tokenizer import RegexTokenCounter
from app.core.config import Settings, get_settings
from app.core.exceptions import (
    ApplicationError,
    ChunkLimitError,
    DocumentHasNoChunksError,
    DocumentNotFoundError,
    EncryptedPDFError,
    ExtractedCharacterLimitError,
    ExtractionFailedError,
    IndexingFailedError,
    InvalidPDFError,
    MimeTypeMismatchError,
    OCRRequiredError,
    StoredFileMissingError,
    UnsupportedFileTypeError,
    WeaviateSchemaMismatchError,
    WorkspaceDocumentMismatchError,
    WorkspaceNotFoundError,
)
from app.embeddings.batching import embed_in_batches
from app.embeddings.factory import create_embedding_provider
from app.embeddings.input import embedding_input_hash, needs_embedding, prepare_embedding_input
from app.extraction.base import DocumentExtractor
from app.extraction.markdown import MarkdownExtractor
from app.extraction.pdf import PDFExtractor
from app.extraction.text import PlainTextExtractor
from app.models.document import Document, DocumentStatus
from app.models.document_chunk import ChunkIndexStatus, DocumentChunk
from app.models.document_processing_job import JobStatus
from app.repositories.document import DocumentRepository
from app.repositories.document_chunk import DocumentChunkRepository
from app.repositories.document_processing_job import DocumentProcessingJobRepository
from app.repositories.workspace import WorkspaceRepository
from app.services.audit import AuditService
from app.storage.local import LocalFileStorage
from app.vectorstore.factory import create_weaviate_repository
from app.vectorstore.models import VectorChunk
from app.worker.celery_app import celery_app

logger = structlog.get_logger(__name__)

PERMANENT_ERRORS = (
    UnsupportedFileTypeError,
    MimeTypeMismatchError,
    EncryptedPDFError,
    InvalidPDFError,
    OCRRequiredError,
    ExtractedCharacterLimitError,
    ChunkLimitError,
    ExtractionFailedError,
    StoredFileMissingError,
    DocumentNotFoundError,
    WorkspaceNotFoundError,
    WorkspaceDocumentMismatchError,
    DocumentHasNoChunksError,
    WeaviateSchemaMismatchError,
)


def _extractor(extension: str, settings: Settings) -> DocumentExtractor:
    if extension == ".pdf":
        return PDFExtractor(
            max_pages=settings.max_pdf_pages,
            minimum_characters=settings.pdf_min_text_characters,
            minimum_per_page=settings.pdf_min_text_per_page,
        )
    if extension in {".md", ".markdown"}:
        return MarkdownExtractor()
    if extension == ".txt":
        return PlainTextExtractor()
    raise ExtractionFailedError


def _vector_object(
    document: Document,
    chunk: DocumentChunk,
    vector: list[float],
    provider_name: str,
    template_version: str,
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
        embedding_model=provider_name,
        embedding_version=template_version,
        created_at=chunk.created_at,
        updated_at=chunk.updated_at,
        vector=vector,
    )


async def _run_pipeline(
    workspace_id_uuid: UUID,
    document_id_uuid: UUID,
    job_id_uuid: UUID,
    processing_version: str,
    task_id: str,
) -> dict[str, Any]:
    settings = get_settings()
    engine = create_async_engine(
        settings.sqlalchemy_database_url,
        pool_pre_ping=True,
    )
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    try:
        async with session_factory() as session:
            jobs = DocumentProcessingJobRepository(session)
            documents = DocumentRepository(session)
            chunks_repo = DocumentChunkRepository(session)
            workspaces = WorkspaceRepository(session)
            storage = LocalFileStorage(settings.upload_directory)
            audit = AuditService(session, settings)

            # Stage 1: Validate
            if await workspaces.get_by_id(workspace_id_uuid) is None:
                raise WorkspaceNotFoundError

            job = await jobs.get_by_id(job_id_uuid)
            if job is None:
                raise ApplicationError("Job not found")

            document = await documents.get_by_id(document_id_uuid)
            if document is None or document.workspace_id != workspace_id_uuid:
                raise WorkspaceDocumentMismatchError

            if document.status == DocumentStatus.DELETED or not document.storage_path:
                raise ApplicationError("Document is deleted or has no storage path")

            if not storage.exists(document.storage_path):
                raise StoredFileMissingError

            await jobs.update_status(
                job,
                JobStatus.VALIDATING,
                stage="validating",
                progress=5,
                task_id=task_id,
            )
            await session.commit()

            # Stage 2: Extract
            await jobs.update_status(
                job,
                JobStatus.EXTRACTING,
                stage="extracting",
                progress=20,
            )
            await session.commit()

            file_path = storage.open(document.storage_path)
            extension = Path(document.original_filename).suffix.lower()
            extractor = _extractor(extension, settings)

            extracted = await asyncio.to_thread(
                extractor.extract,
                file_path,
                title=document.title,
            )

            if extracted.character_count > settings.max_extracted_characters:
                raise ExtractedCharacterLimitError(settings.max_extracted_characters)

            # Stage 3: Chunk
            await jobs.update_status(
                job,
                JobStatus.CHUNKING,
                stage="chunking",
                progress=40,
            )
            await session.commit()

            chunker = StructureAwareChunker(
                RegexTokenCounter(),
                target_tokens=settings.chunk_target_tokens,
                max_tokens=settings.chunk_max_tokens,
                overlap_tokens=settings.chunk_overlap_tokens,
                min_tokens=settings.chunk_min_tokens,
            )
            source_type = extension.lstrip(".")
            generated_chunks = chunker.chunk(extracted, source_type)

            if len(generated_chunks) > settings.max_chunks_per_document:
                raise ChunkLimitError(settings.max_chunks_per_document)
            if not generated_chunks:
                raise ExtractionFailedError

            chunk_records = await chunks_repo.replace_document_chunks(
                document.id,
                workspace_id_uuid,
                generated_chunks,
            )
            document.page_count = len(extracted.pages)
            document.chunk_count = len(chunk_records)
            await documents.update_status(document, DocumentStatus.READY)
            await session.commit()

            # Stage 4: Embedding
            await jobs.update_status(
                job,
                JobStatus.EMBEDDING,
                stage="embedding",
                progress=65,
            )
            await session.commit()

            provider = create_embedding_provider(settings)
            vectors_repo = create_weaviate_repository(settings)

            try:
                await vectors_repo.ensure_collection()
                all_chunks = await chunks_repo.all_by_document(document.id)
                hashes = {
                    c.id: embedding_input_hash(
                        c,
                        model_name=provider.model_name,
                        dimensions=provider.dimensions,
                        template_version=settings.embedding_input_template_version,
                    )
                    for c in all_chunks
                }
                stale_chunks = [c for c in all_chunks if needs_embedding(c, hashes[c.id])]

                if stale_chunks:
                    for c in stale_chunks:
                        c.index_status = ChunkIndexStatus.EMBEDDING
                        c.embedding_input_hash = hashes[c.id]
                        c.embedding_model = provider.model_name
                        c.embedding_dimensions = provider.dimensions
                        c.index_error = None
                    await session.commit()
                    for c in stale_chunks:
                        if type(c).__module__ != "unittest.mock" and hasattr(
                            type(c), "__tablename__"
                        ):
                            await session.refresh(c)

                    embedding_inputs = [
                        prepare_embedding_input(
                            document,
                            c,
                            max_tokens=settings.embedding_max_input_tokens,
                        )
                        for c in stale_chunks
                    ]
                    vectors = await embed_in_batches(provider, embedding_inputs)

                    # Stage 5: Weaviate Indexing
                    await jobs.update_status(
                        job,
                        JobStatus.INDEXING,
                        stage="indexing",
                        progress=85,
                    )
                    await session.commit()

                    vector_objects = [
                        _vector_object(
                            document,
                            c,
                            vector,
                            provider.model_name,
                            settings.embedding_input_template_version,
                        )
                        for c, vector in zip(stale_chunks, vectors, strict=True)
                    ]
                    await vectors_repo.bulk_upsert(vector_objects)

                    now = datetime.now(UTC)
                    for c in stale_chunks:
                        c.index_status = ChunkIndexStatus.INDEXED
                        c.embedded_at = now
                        c.indexed_at = now
                        c.index_error = None
                    await session.commit()

                # Stage 6: Verification
                await jobs.update_status(
                    job,
                    JobStatus.VERIFYING,
                    stage="verifying",
                    progress=95,
                )
                await session.commit()

                chunk_counts = await chunks_repo.index_status_counts(document.id)
                indexed_count = chunk_counts.get(ChunkIndexStatus.INDEXED, 0)
                total_count = len(all_chunks)

                if total_count == 0 or indexed_count != total_count:
                    raise IndexingFailedError(
                        f"Verification failed: indexed {indexed_count}/{total_count} chunks"
                    )

                # Stage 7: Completion
                await documents.update_status(document, DocumentStatus.SEARCHABLE)
                await jobs.update_status(
                    job,
                    JobStatus.COMPLETED,
                    stage="completed",
                    progress=100,
                )
                await audit.record(
                    action="document.process_and_index",
                    resource_type="document",
                    resource_id=document.id,
                    workspace_id=workspace_id_uuid,
                    actor_user_id=job.created_by_user_id,
                    outcome="success",
                )
                await session.commit()

                logger.info(
                    "document_processing_completed",
                    workspace_id=str(workspace_id_uuid),
                    document_id=str(document_id_uuid),
                    job_id=str(job_id_uuid),
                    chunk_count=total_count,
                )
                return {
                    "status": "completed",
                    "document_id": str(document_id_uuid),
                    "job_id": str(job_id_uuid),
                    "total_chunks": total_count,
                }

            finally:
                await vectors_repo.close()

    finally:
        await engine.dispose()


@celery_app.task(
    name="app.worker.tasks.process_and_index_document",
    bind=True,
    ignore_result=False,
)
def process_and_index_document(
    self,
    workspace_id: str,
    document_id: str,
    job_id: str,
    processing_version: str = "v1",
) -> dict[str, Any]:
    workspace_id_uuid = UUID(workspace_id)
    document_id_uuid = UUID(document_id)
    job_id_uuid = UUID(job_id)
    task_id = str(self.request.id)

    logger.info(
        "task_execution_started",
        task_id=task_id,
        workspace_id=workspace_id,
        document_id=document_id,
        job_id=job_id,
        processing_version=processing_version,
    )

    try:
        return asyncio.run(
            _run_pipeline(
                workspace_id_uuid,
                document_id_uuid,
                job_id_uuid,
                processing_version,
                task_id,
            )
        )
    except PERMANENT_ERRORS as exc:
        safe_msg = (
            exc.message
            if isinstance(exc, ApplicationError)
            else "Processing failed due to permanent document error"
        )
        logger.warning(
            "task_permanent_failure",
            task_id=task_id,
            job_id=job_id,
            document_id=document_id,
            error_code=type(exc).__name__,
        )
        asyncio.run(
            _mark_failed(
                workspace_id_uuid,
                document_id_uuid,
                job_id_uuid,
                type(exc).__name__,
                safe_msg,
            )
        )
        return {
            "status": "failed",
            "job_id": job_id,
            "document_id": document_id,
            "error": safe_msg,
        }
    except Exception as exc:
        settings = get_settings()
        attempt = self.request.retries + 1
        max_attempts = settings.document_processing_max_retries

        if attempt < max_attempts:
            delay = (
                settings.document_processing_retry_base_seconds * (3 ** (attempt - 1))
            ) + random.uniform(0.0, 1.5)
            logger.warning(
                "task_transient_failure_retrying",
                task_id=task_id,
                job_id=job_id,
                document_id=document_id,
                attempt=attempt,
                delay=delay,
                reason=type(exc).__name__,
            )
            asyncio.run(
                _mark_retrying(
                    job_id_uuid,
                    attempt,
                    delay=delay,
                )
            )
            raise self.retry(exc=exc, countdown=delay) from exc
        else:
            safe_msg = "Processing failed after maximum retry attempts"
            logger.error(
                "task_max_retries_exceeded",
                task_id=task_id,
                job_id=job_id,
                document_id=document_id,
                attempts=attempt,
                reason=type(exc).__name__,
            )
            asyncio.run(
                _mark_failed(
                    workspace_id_uuid,
                    document_id_uuid,
                    job_id_uuid,
                    type(exc).__name__,
                    safe_msg,
                )
            )
            return {
                "status": "failed",
                "job_id": job_id,
                "document_id": document_id,
                "error": safe_msg,
            }


async def _mark_failed(
    workspace_id: UUID,
    document_id: UUID,
    job_id: UUID,
    error_code: str,
    error_message: str,
) -> None:
    settings = get_settings()
    engine = create_async_engine(settings.sqlalchemy_database_url)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with session_factory() as session:
            jobs = DocumentProcessingJobRepository(session)
            documents = DocumentRepository(session)

            job = await jobs.get_by_id(job_id)
            if job and job.status not in (
                JobStatus.COMPLETED,
                JobStatus.FAILED,
                JobStatus.CANCELLED,
            ):
                await jobs.update_status(
                    job,
                    JobStatus.FAILED,
                    error_code=error_code,
                    error_message=error_message,
                )

            doc = await documents.get_by_id(document_id)
            if doc and doc.status not in (DocumentStatus.SEARCHABLE, DocumentStatus.DELETED):
                await documents.update_status(
                    doc,
                    DocumentStatus.FAILED,
                    error_message=error_message,
                )

            await session.commit()
    finally:
        await engine.dispose()


async def _mark_retrying(
    job_id: UUID,
    attempt_count: int,
    delay: int,
) -> None:
    settings = get_settings()
    engine = create_async_engine(settings.sqlalchemy_database_url)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with session_factory() as session:
            jobs = DocumentProcessingJobRepository(session)
            job = await jobs.get_by_id(job_id)
            if job and job.status not in (
                JobStatus.COMPLETED,
                JobStatus.FAILED,
                JobStatus.CANCELLED,
            ):
                job.attempt_count = attempt_count
                await jobs.update_status(
                    job,
                    JobStatus.RETRYING,
                    error_message=f"Transient failure. Retrying in {delay}s",
                )
            await session.commit()
    finally:
        await engine.dispose()
