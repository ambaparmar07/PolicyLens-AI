from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select

from app.api.dependencies import DatabaseSession
from app.auth.dependencies import CurrentUser, authorize_workspace_route
from app.core.config import get_settings
from app.core.exceptions import DocumentNotFoundError
from app.models.document import Document
from app.models.document_dead_letter import DocumentDeadLetter
from app.models.document_outbox import DocumentOutboxEvent, OutboxStatus
from app.models.document_processing_job import (
    ACTIVE_JOB_STATUSES,
    DocumentProcessingJob,
    JobStatus,
)
from app.repositories.document import DocumentRepository
from app.repositories.document_dead_letter import DocumentDeadLetterRepository
from app.repositories.document_outbox import DocumentOutboxRepository
from app.repositories.document_processing_job import DocumentProcessingJobRepository
from app.services.job_recovery import JobRecoveryService
from app.services.outbox_dispatcher import OutboxDispatcher

router = APIRouter(
    prefix="/workspaces/{workspace_id}/admin/document-processing",
    dependencies=[Depends(authorize_workspace_route)],
)

PaginationLimit = Annotated[int, Query(ge=1, le=100)]
PaginationOffset = Annotated[int, Query(ge=0)]


@router.get("/stats")
async def get_processing_stats(
    workspace_id: UUID,
    session: DatabaseSession,
) -> dict[str, Any]:
    active = await session.scalar(
        select(func.count()).where(
            DocumentProcessingJob.workspace_id == workspace_id,
            DocumentProcessingJob.status.in_(ACTIVE_JOB_STATUSES),
        )
    )
    completed = await session.scalar(
        select(func.count()).where(
            DocumentProcessingJob.workspace_id == workspace_id,
            DocumentProcessingJob.status == JobStatus.COMPLETED,
        )
    )
    failed = await session.scalar(
        select(func.count()).where(
            DocumentProcessingJob.workspace_id == workspace_id,
            DocumentProcessingJob.status == JobStatus.FAILED,
        )
    )
    pending_outbox = await session.scalar(
        select(func.count()).where(
            DocumentOutboxEvent.workspace_id == workspace_id,
            DocumentOutboxEvent.status == OutboxStatus.PENDING,
        )
    )
    failed_outbox = await session.scalar(
        select(func.count()).where(
            DocumentOutboxEvent.workspace_id == workspace_id,
            DocumentOutboxEvent.status == OutboxStatus.FAILED,
        )
    )
    dead_letters = await session.scalar(
        select(func.count()).where(
            DocumentDeadLetter.workspace_id == workspace_id,
        )
    )
    return {
        "workspace_id": str(workspace_id),
        "active_jobs": active or 0,
        "completed_jobs": completed or 0,
        "failed_jobs": failed or 0,
        "pending_outbox": pending_outbox or 0,
        "failed_outbox": failed_outbox or 0,
        "dead_letters": dead_letters or 0,
    }


@router.get("/outbox")
async def list_outbox_events(
    workspace_id: UUID,
    session: DatabaseSession,
    limit: PaginationLimit = 20,
    offset: PaginationOffset = 0,
) -> dict[str, Any]:
    outbox_repo = DocumentOutboxRepository(session)
    events = await outbox_repo.list_pending(limit=limit)
    filtered = [e for e in events if e.workspace_id == workspace_id]
    return {
        "items": [
            {
                "id": str(e.id),
                "document_id": str(e.document_id),
                "job_id": str(e.job_id),
                "event_type": e.event_type,
                "status": e.status,
                "retry_count": e.retry_count,
                "error_message": e.error_message,
                "created_at": e.created_at.isoformat(),
            }
            for e in filtered
        ],
        "total": len(filtered),
    }


@router.get("/stale")
async def list_stale_jobs(
    workspace_id: UUID,
    session: DatabaseSession,
    timeout_seconds: Annotated[int, Query(ge=60, le=86400)] = 600,
) -> dict[str, Any]:
    settings = get_settings()
    recovery_service = JobRecoveryService(session, settings)
    stale_jobs = await recovery_service.find_stale_jobs(stale_timeout_seconds=timeout_seconds)
    filtered = [j for j in stale_jobs if j.workspace_id == workspace_id]
    return {
        "items": [
            {
                "job_id": str(j.id),
                "document_id": str(j.document_id),
                "status": j.status,
                "current_stage": j.current_stage,
                "progress_percent": j.progress_percent,
                "last_heartbeat_at": j.last_heartbeat_at.isoformat() if j.last_heartbeat_at else None,
                "attempt_count": j.attempt_count,
                "max_attempts": j.max_attempts,
            }
            for j in filtered
        ],
        "total": len(filtered),
    }


@router.get("/dead-letter")
async def list_dead_letters(
    workspace_id: UUID,
    session: DatabaseSession,
    limit: PaginationLimit = 20,
    offset: PaginationOffset = 0,
) -> dict[str, Any]:
    dead_repo = DocumentDeadLetterRepository(session)
    items, total = await dead_repo.list_by_workspace(workspace_id, limit=limit, offset=offset)
    return {
        "items": [
            {
                "id": str(d.id),
                "document_id": str(d.document_id),
                "job_id": str(d.job_id) if d.job_id else None,
                "error_code": d.error_code,
                "safe_error_message": d.safe_error_message,
                "attempt_count": d.attempt_count,
                "created_at": d.created_at.isoformat(),
            }
            for d in items
        ],
        "total": total,
    }


@router.post("/recover")
async def recover_stale_jobs(
    workspace_id: UUID,
    session: DatabaseSession,
    dry_run: Annotated[bool, Query()] = False,
    timeout_seconds: Annotated[int, Query(ge=60, le=86400)] = 600,
) -> dict[str, Any]:
    settings = get_settings()
    recovery_service = JobRecoveryService(session, settings)
    result = await recovery_service.recover_stale_jobs(
        stale_timeout_seconds=timeout_seconds,
        dry_run=dry_run,
    )
    return {
        "stale_jobs_found": result.stale_jobs_found,
        "jobs_retried": result.jobs_retried,
        "jobs_failed": result.jobs_failed,
        "dry_run": dry_run,
    }


@router.post("/retry-outbox")
async def retry_outbox_events(
    workspace_id: UUID,
    session: DatabaseSession,
) -> dict[str, Any]:
    settings = get_settings()
    dispatcher = OutboxDispatcher(session, settings)
    published = await dispatcher.dispatch_pending()
    return {"events_published": published}


@router.post("/reindex/{document_id}")
async def admin_reindex_document(
    workspace_id: UUID,
    document_id: UUID,
    session: DatabaseSession,
    user: CurrentUser,
) -> dict[str, Any]:
    doc_repo = DocumentRepository(session)
    job_repo = DocumentProcessingJobRepository(session)
    document = await doc_repo.get_by_id(document_id)
    if document is None or document.workspace_id != workspace_id:
        raise DocumentNotFoundError

    job = await job_repo.create(
        {
            "workspace_id": workspace_id,
            "document_id": document.id,
            "job_type": JobStatus.INDEXING,
            "status": JobStatus.QUEUED,
            "current_stage": "queued",
            "progress_percent": 0,
            "attempt_count": 0,
            "max_attempts": 3,
            "created_by_user_id": user.id,
        }
    )
    await session.commit()
    return {"job_id": str(job.id), "status": job.status}
