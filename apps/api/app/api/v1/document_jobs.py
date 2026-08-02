from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query, status

from app.api.dependencies import DatabaseSession
from app.auth.dependencies import CurrentUser, authorize_workspace_route
from app.core.config import get_settings
from app.core.exceptions import (
    DocumentNotFoundError,
    DocumentProcessingJobNotFoundError,
    InvalidJobStatusForCancelError,
    InvalidJobStatusForRetryError,
)
from app.models.document import DocumentStatus
from app.models.document_processing_job import (
    ACTIVE_JOB_STATUSES,
    JobStatus,
    JobType,
)
from app.repositories.document import DocumentRepository
from app.repositories.document_outbox import DocumentOutboxRepository
from app.repositories.document_processing_job import DocumentProcessingJobRepository
from app.schemas.document_job import (
    ActiveDocumentJobListResponse,
    ActiveDocumentJobResponse,
    DocumentJobListResponse,
    DocumentProcessingJobResponse,
)
from app.services.audit import AuditService
from app.services.outbox_dispatcher import OutboxDispatcher

router = APIRouter(
    prefix="/workspaces/{workspace_id}",
    dependencies=[Depends(authorize_workspace_route)],
)

PaginationLimit = Annotated[int, Query(ge=1, le=100)]
PaginationOffset = Annotated[int, Query(ge=0)]


@router.get(
    "/document-jobs/active",
    response_model=ActiveDocumentJobListResponse,
)
async def list_active_document_jobs(
    workspace_id: UUID,
    session: DatabaseSession,
) -> ActiveDocumentJobListResponse:
    job_repo = DocumentProcessingJobRepository(session)
    doc_repo = DocumentRepository(session)
    active_jobs = await job_repo.list_active_by_workspace(workspace_id)
    items: list[ActiveDocumentJobResponse] = []
    for job in active_jobs:
        document = await doc_repo.get_by_id(job.document_id)
        items.append(
            ActiveDocumentJobResponse(
                job_id=job.id,
                document_id=job.document_id,
                document_title=document.title if document else "Document",
                status=job.status,
                current_stage=job.current_stage,
                progress_percent=job.progress_percent,
                started_at=job.started_at,
                created_at=job.created_at,
            )
        )
    return ActiveDocumentJobListResponse(items=items, total=len(items))


@router.get(
    "/document-jobs/{job_id}",
    response_model=DocumentProcessingJobResponse,
)
async def get_document_job(
    workspace_id: UUID,
    job_id: UUID,
    session: DatabaseSession,
) -> DocumentProcessingJobResponse:
    job_repo = DocumentProcessingJobRepository(session)
    job = await job_repo.get_by_id(job_id)
    if job is None or job.workspace_id != workspace_id:
        raise DocumentProcessingJobNotFoundError
    return DocumentProcessingJobResponse.model_validate(job)


@router.get(
    "/documents/{document_id}/jobs",
    response_model=DocumentJobListResponse,
)
async def list_document_jobs_history(
    workspace_id: UUID,
    document_id: UUID,
    session: DatabaseSession,
    limit: PaginationLimit = 20,
    offset: PaginationOffset = 0,
) -> DocumentJobListResponse:
    doc_repo = DocumentRepository(session)
    job_repo = DocumentProcessingJobRepository(session)
    document = await doc_repo.get_by_id(document_id)
    if document is None or document.workspace_id != workspace_id:
        raise DocumentNotFoundError
    jobs, total = await job_repo.list_by_document(document_id, limit=limit, offset=offset)
    return DocumentJobListResponse(
        items=[DocumentProcessingJobResponse.model_validate(j) for j in jobs],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/document-jobs/{job_id}/retry",
    response_model=DocumentProcessingJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def retry_document_job(
    workspace_id: UUID,
    job_id: UUID,
    session: DatabaseSession,
    user: CurrentUser,
) -> DocumentProcessingJobResponse:
    settings = get_settings()
    job_repo = DocumentProcessingJobRepository(session)
    doc_repo = DocumentRepository(session)
    outbox_repo = DocumentOutboxRepository(session)
    audit = AuditService(session, settings)

    job = await job_repo.get_by_id(job_id)
    if job is None or job.workspace_id != workspace_id:
        raise DocumentProcessingJobNotFoundError

    if job.status not in (JobStatus.FAILED, JobStatus.CANCELLED):
        raise InvalidJobStatusForRetryError(job.status.value)

    document = await doc_repo.get_by_id(job.document_id)
    if document is None or document.workspace_id != workspace_id:
        raise DocumentNotFoundError

    new_job_id = uuid4()
    new_job = await job_repo.create(
        {
            "id": new_job_id,
            "workspace_id": workspace_id,
            "document_id": document.id,
            "job_type": JobType.REPROCESS,
            "status": JobStatus.QUEUED,
            "current_stage": "queued",
            "progress_percent": 0,
            "attempt_count": 0,
            "max_attempts": settings.document_processing_max_retries,
            "created_by_user_id": user.id,
            "input_checksum": document.checksum,
            "processing_version": "v1",
            "chunking_version": "v1",
        }
    )

    outbox_event = await outbox_repo.create(
        workspace_id=workspace_id,
        document_id=document.id,
        job_id=new_job_id,
        event_type="document.reprocess",
        payload_json={
            "workspace_id": str(workspace_id),
            "document_id": str(document.id),
            "job_id": str(new_job_id),
            "processing_version": "v1",
        },
    )

    await doc_repo.update_status(document, DocumentStatus.QUEUED)

    await audit.record(
        action="document_job.retry",
        resource_type="document_job",
        resource_id=new_job_id,
        workspace_id=workspace_id,
        actor_user_id=user.id,
        outcome="success",
    )

    await session.commit()

    if settings.background_jobs_enabled:
        await OutboxDispatcher(session, settings).dispatch(outbox_event)

    return DocumentProcessingJobResponse.model_validate(new_job)


@router.post(
    "/document-jobs/{job_id}/cancel",
    response_model=DocumentProcessingJobResponse,
)
async def cancel_document_job(
    workspace_id: UUID,
    job_id: UUID,
    session: DatabaseSession,
    user: CurrentUser,
) -> DocumentProcessingJobResponse:
    settings = get_settings()
    job_repo = DocumentProcessingJobRepository(session)
    doc_repo = DocumentRepository(session)
    audit = AuditService(session, settings)

    job = await job_repo.get_by_id(job_id)
    if job is None or job.workspace_id != workspace_id:
        raise DocumentProcessingJobNotFoundError

    if job.status not in ACTIVE_JOB_STATUSES:
        raise InvalidJobStatusForCancelError(job.status.value)

    updated_job = await job_repo.update_status(
        job,
        JobStatus.CANCELLED,
        stage="cancelled",
        error_message="Cancelled by user",
    )

    document = await doc_repo.get_by_id(job.document_id)
    if document and document.status not in (DocumentStatus.SEARCHABLE, DocumentStatus.DELETED):
        await doc_repo.update_status(
            document,
            DocumentStatus.FAILED,
            error_message="Processing cancelled by user",
        )

    await audit.record(
        action="document_job.cancel",
        resource_type="document_job",
        resource_id=job.id,
        workspace_id=workspace_id,
        actor_user_id=user.id,
        outcome="success",
    )

    await session.commit()

    return DocumentProcessingJobResponse.model_validate(updated_job)
