from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select

from app.api.dependencies import DatabaseSession
from app.auth.dependencies import CurrentUser, authorize_workspace_route
from app.core.config import get_settings
from app.core.exceptions import DocumentNotFoundError
from app.models.document import Document, DocumentStatus
from app.models.document_processing_job import JobStatus, JobType
from app.models.document_version import DocumentVersion
from app.repositories.document import DocumentRepository
from app.repositories.document_outbox import DocumentOutboxRepository
from app.repositories.document_processing_job import DocumentProcessingJobRepository
from app.services.outbox_dispatcher import OutboxDispatcher

router = APIRouter(
    prefix="/workspaces/{workspace_id}/documents/{document_id}",
    dependencies=[Depends(authorize_workspace_route)],
)


@router.get("/versions")
async def list_document_versions(
    workspace_id: UUID,
    document_id: UUID,
    session: DatabaseSession,
) -> dict[str, Any]:
    doc_repo = DocumentRepository(session)
    doc = await doc_repo.get_by_id(document_id)
    if doc is None or doc.workspace_id != workspace_id:
        raise DocumentNotFoundError

    result = await session.execute(
        select(DocumentVersion)
        .where(
            DocumentVersion.workspace_id == workspace_id,
            DocumentVersion.document_id == document_id,
        )
        .order_by(DocumentVersion.version_number.desc())
    )
    versions = list(result.scalars())
    return {
        "items": [
            {
                "id": str(v.id),
                "version_number": v.version_number,
                "title": v.title,
                "checksum": v.checksum,
                "file_size_bytes": v.file_size_bytes,
                "processing_job_id": str(v.processing_job_id) if v.processing_job_id else None,
                "created_at": v.created_at.isoformat(),
            }
            for v in versions
        ],
        "total": len(versions),
    }


@router.get("/versions/{version_number}")
async def get_document_version(
    workspace_id: UUID,
    document_id: UUID,
    version_number: int,
    session: DatabaseSession,
) -> dict[str, Any]:
    result = await session.execute(
        select(DocumentVersion).where(
            DocumentVersion.workspace_id == workspace_id,
            DocumentVersion.document_id == document_id,
            DocumentVersion.version_number == version_number,
        )
    )
    version = result.scalar_one_or_none()
    if version is None:
        raise DocumentNotFoundError

    return {
        "id": str(version.id),
        "version_number": version.version_number,
        "title": version.title,
        "checksum": version.checksum,
        "file_size_bytes": version.file_size_bytes,
        "storage_path": version.storage_path,
        "processing_job_id": str(version.processing_job_id) if version.processing_job_id else None,
        "created_at": version.created_at.isoformat(),
    }


@router.post("/restore/{version_number}", status_code=status.HTTP_202_ACCEPTED)
async def restore_document_version(
    workspace_id: UUID,
    document_id: UUID,
    version_number: int,
    session: DatabaseSession,
    user: CurrentUser,
) -> dict[str, Any]:
    settings = get_settings()
    doc_repo = DocumentRepository(session)
    job_repo = DocumentProcessingJobRepository(session)
    outbox_repo = DocumentOutboxRepository(session)

    doc = await doc_repo.get_by_id(document_id)
    if doc is None or doc.workspace_id != workspace_id:
        raise DocumentNotFoundError

    result = await session.execute(
        select(DocumentVersion).where(
            DocumentVersion.workspace_id == workspace_id,
            DocumentVersion.document_id == document_id,
            DocumentVersion.version_number == version_number,
        )
    )
    version = result.scalar_one_or_none()
    if version is None:
        raise DocumentNotFoundError

    # Create a new reprocessing job to restore version content safely
    job = await job_repo.create(
        {
            "workspace_id": workspace_id,
            "document_id": document_id,
            "job_type": JobType.REPROCESS,
            "status": JobStatus.QUEUED,
            "current_stage": "queued",
            "progress_percent": 0,
            "attempt_count": 0,
            "max_attempts": 3,
            "created_by_user_id": user.id,
            "input_checksum": version.checksum,
        }
    )

    outbox = await outbox_repo.create(
        workspace_id=workspace_id,
        document_id=document_id,
        job_id=job.id,
        event_type="document.restore_version",
        payload_json={
            "workspace_id": str(workspace_id),
            "document_id": str(document_id),
            "job_id": str(job.id),
            "restored_version": version_number,
            "processing_version": "v1",
        },
    )

    await doc_repo.update_status(doc, DocumentStatus.QUEUED)
    await session.commit()

    if settings.background_jobs_enabled:
        await OutboxDispatcher(session, settings).dispatch(outbox)

    return {
        "message": f"Document version {version_number} restore scheduled successfully.",
        "job_id": str(job.id),
        "status": job.status,
    }
