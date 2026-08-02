from collections.abc import AsyncIterator
from pathlib import Path
from typing import NamedTuple
from uuid import UUID, uuid4

from fastapi import UploadFile
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import (
    DuplicateDocumentChecksumError,
    EmptyFileError,
    FileTooLargeError,
    MimeTypeMismatchError,
    UnsupportedFileTypeError,
)
from app.models.document import Document, DocumentStatus
from app.models.document_outbox import DocumentOutboxEvent
from app.models.document_processing_job import DocumentProcessingJob, JobStatus, JobType
from app.repositories.document import DocumentRepository
from app.repositories.document_outbox import DocumentOutboxRepository
from app.repositories.document_processing_job import DocumentProcessingJobRepository
from app.repositories.workspace import WorkspaceRepository
from app.services.audit import AuditService
from app.services.outbox_dispatcher import OutboxDispatcher
from app.storage.base import FileStorage
from app.storage.local import sanitize_filename

ALLOWED_MIME_TYPES = {
    ".pdf": {"application/pdf"},
    ".md": {"text/markdown", "text/x-markdown", "text/plain"},
    ".markdown": {"text/markdown", "text/x-markdown", "text/plain"},
    ".txt": {"text/plain"},
}


class UploadResult(NamedTuple):
    document: Document
    job: DocumentProcessingJob


class DocumentUploadService:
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
        self._workspaces = WorkspaceRepository(session)
        self._jobs = DocumentProcessingJobRepository(session)
        self._outbox = DocumentOutboxRepository(session)
        self._audit = AuditService(session, settings)
        self._dispatcher = OutboxDispatcher(session, settings)

    def _validate_type(self, filename: str, content_type: str | None) -> str:
        extension = Path(filename).suffix.lower()
        if extension not in ALLOWED_MIME_TYPES:
            raise UnsupportedFileTypeError
        normalized_mime = (content_type or "").split(";", 1)[0].strip().lower()
        if normalized_mime not in ALLOWED_MIME_TYPES[extension]:
            raise MimeTypeMismatchError
        return extension

    async def upload(
        self,
        workspace_id: UUID,
        file: UploadFile,
        *,
        title: str | None = None,
        created_by_user_id: UUID | None = None,
    ) -> UploadResult:
        if await self._workspaces.get_by_id(workspace_id) is None:
            from app.core.exceptions import WorkspaceNotFoundError

            raise WorkspaceNotFoundError

        original = file.filename or ""
        sanitized = sanitize_filename(original)
        extension = self._validate_type(sanitized, file.content_type)
        document_id = uuid4()
        job_id = uuid4()
        relative_path = f"{workspace_id}/{document_id}/{sanitized}"
        observed = bytearray()
        total = 0

        async def chunks() -> AsyncIterator[bytes]:
            nonlocal total
            while chunk := await file.read(64 * 1024):
                total += len(chunk)
                if total > self._settings.max_upload_size_bytes:
                    raise FileTooLargeError(self._settings.max_upload_size_bytes)
                if len(observed) < 8:
                    observed.extend(chunk[: 8 - len(observed)])
                yield chunk

        try:
            size, checksum = await self._storage.save(relative_path, chunks())
        finally:
            await file.close()

        if size == 0:
            await self._storage.delete(relative_path)
            raise EmptyFileError

        if extension == ".pdf" and not bytes(observed).startswith(b"%PDF-"):
            await self._storage.delete(relative_path)
            raise MimeTypeMismatchError

        if extension != ".pdf" and b"\x00" in observed:
            await self._storage.delete(relative_path)
            raise MimeTypeMismatchError

        if await self._documents.find_by_checksum(workspace_id, checksum):
            await self._storage.delete(relative_path)
            raise DuplicateDocumentChecksumError

        # Within ONE database transaction: create Document, Job, Outbox, and Audit
        try:
            document = await self._documents.create(
                workspace_id,
                {
                    "id": document_id,
                    "original_filename": original,
                    "title": (title or Path(sanitized).stem).strip(),
                    "file_extension": extension,
                    "mime_type": file.content_type,
                    "created_by_user_id": created_by_user_id,
                    "storage_path": relative_path,
                    "checksum": checksum,
                    "file_size_bytes": size,
                    "status": DocumentStatus.QUEUED,
                },
            )

            job = await self._jobs.create(
                {
                    "id": job_id,
                    "workspace_id": workspace_id,
                    "document_id": document_id,
                    "job_type": JobType.PROCESS_AND_INDEX,
                    "status": JobStatus.QUEUED,
                    "current_stage": "queued",
                    "progress_percent": 0,
                    "attempt_count": 0,
                    "max_attempts": self._settings.document_processing_max_retries,
                    "created_by_user_id": created_by_user_id,
                    "input_checksum": checksum,
                    "processing_version": "v1",
                    "chunking_version": "v1",
                }
            )

            outbox_event = await self._outbox.create(
                workspace_id=workspace_id,
                document_id=document_id,
                job_id=job_id,
                event_type="document.upload",
                payload_json={
                    "workspace_id": str(workspace_id),
                    "document_id": str(document_id),
                    "job_id": str(job_id),
                    "processing_version": "v1",
                },
            )

            await self._audit.record(
                action="document.upload",
                resource_type="document",
                resource_id=document_id,
                workspace_id=workspace_id,
                actor_user_id=created_by_user_id,
                outcome="success",
            )

            await self._session.commit()
        except IntegrityError as exception:
            await self._session.rollback()
            await self._storage.delete(relative_path)
            raise DuplicateDocumentChecksumError from exception

        # Post-commit: publish outbox event
        if self._settings.background_jobs_enabled:
            await self._dispatcher.dispatch(outbox_event)

        return UploadResult(document=document, job=job)
