from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from app.core.config import get_settings
from app.core.exceptions import (
    DocumentProcessingJobNotFoundError,
    InvalidJobStatusForCancelError,
    InvalidJobStatusForRetryError,
    PermissionDeniedError,
)
from app.models.document import DocumentStatus
from app.models.document_processing_job import (
    DocumentProcessingJob,
    JobStatus,
    JobType,
)
from app.models.identity import WorkspaceRole
from app.schemas.document_job import DocumentProcessingJobResponse


def _create_mock_job(
    workspace_id,
    document_id,
    job_status=JobStatus.QUEUED,
    job_id=None,
):
    return DocumentProcessingJob(
        id=job_id or uuid4(),
        workspace_id=workspace_id,
        document_id=document_id,
        job_type=JobType.PROCESS_AND_INDEX,
        status=job_status,
        current_stage="queued" if job_status == JobStatus.QUEUED else job_status.value,
        progress_percent=0,
        attempt_count=0,
        max_attempts=3,
    )


def test_job_response_schema_properties() -> None:
    workspace_id = uuid4()
    document_id = uuid4()
    job = _create_mock_job(workspace_id, document_id, JobStatus.FAILED)

    response = DocumentProcessingJobResponse.model_validate(job)
    assert response.can_retry is True
    assert response.can_cancel is False

    active_job = _create_mock_job(workspace_id, document_id, JobStatus.EXTRACTING)
    active_response = DocumentProcessingJobResponse.model_validate(active_job)
    assert active_response.can_retry is False
    assert active_response.can_cancel is True


@pytest.mark.asyncio
async def test_retry_valid_and_invalid_status_transitions() -> None:
    workspace_id = uuid4()
    document_id = uuid4()
    session = AsyncMock()
    user = MagicMock(id=uuid4())

    job_repo = AsyncMock()
    doc_repo = AsyncMock()
    outbox_repo = AsyncMock()

    failed_job = _create_mock_job(workspace_id, document_id, JobStatus.FAILED)
    job_repo.get_by_id.return_value = failed_job

    mock_doc = MagicMock(id=document_id, workspace_id=workspace_id, checksum="sum123")
    doc_repo.get_by_id.return_value = mock_doc

    new_job = _create_mock_job(workspace_id, document_id, JobStatus.QUEUED)
    job_repo.create.return_value = new_job

    with (
        patch("app.api.v1.document_jobs.DocumentProcessingJobRepository", return_value=job_repo),
        patch("app.api.v1.document_jobs.DocumentRepository", return_value=doc_repo),
        patch("app.api.v1.document_jobs.DocumentOutboxRepository", return_value=outbox_repo),
        patch("app.api.v1.document_jobs.AuditService", return_value=AsyncMock()),
        patch("app.api.v1.document_jobs.OutboxDispatcher") as dispatcher_cls,
    ):
        dispatcher_instance = AsyncMock()
        dispatcher_cls.return_value = dispatcher_instance

        from app.api.v1.document_jobs import retry_document_job

        res = await retry_document_job(workspace_id, failed_job.id, session, user)
        assert res.id == new_job.id
        job_repo.create.assert_called_once()
        outbox_repo.create.assert_called_once()


@pytest.mark.asyncio
async def test_retry_rejected_for_active_or_completed_job() -> None:
    workspace_id = uuid4()
    document_id = uuid4()
    session = AsyncMock()
    user = MagicMock(id=uuid4())

    job_repo = AsyncMock()
    active_job = _create_mock_job(workspace_id, document_id, JobStatus.EXTRACTING)
    job_repo.get_by_id.return_value = active_job

    with (
        patch("app.api.v1.document_jobs.DocumentProcessingJobRepository", return_value=job_repo),
    ):
        from app.api.v1.document_jobs import retry_document_job

        with pytest.raises(InvalidJobStatusForRetryError):
            await retry_document_job(workspace_id, active_job.id, session, user)


@pytest.mark.asyncio
async def test_cancel_valid_active_job() -> None:
    workspace_id = uuid4()
    document_id = uuid4()
    session = AsyncMock()
    user = MagicMock(id=uuid4())

    job_repo = AsyncMock()
    doc_repo = AsyncMock()

    active_job = _create_mock_job(workspace_id, document_id, JobStatus.EMBEDDING)
    job_repo.get_by_id.return_value = active_job

    cancelled_job = _create_mock_job(workspace_id, document_id, JobStatus.CANCELLED)
    job_repo.update_status.return_value = cancelled_job

    mock_doc = MagicMock(id=document_id, status=DocumentStatus.PROCESSING)
    doc_repo.get_by_id.return_value = mock_doc

    with (
        patch("app.api.v1.document_jobs.DocumentProcessingJobRepository", return_value=job_repo),
        patch("app.api.v1.document_jobs.DocumentRepository", return_value=doc_repo),
        patch("app.api.v1.document_jobs.AuditService", return_value=AsyncMock()),
    ):
        from app.api.v1.document_jobs import cancel_document_job

        res = await cancel_document_job(workspace_id, active_job.id, session, user)
        assert res.status == JobStatus.CANCELLED
        job_repo.update_status.assert_called_once()
        doc_repo.update_status.assert_called_once_with(
            mock_doc,
            DocumentStatus.FAILED,
            error_message="Processing cancelled by user",
        )


@pytest.mark.asyncio
async def test_cancel_rejected_for_completed_or_failed_job() -> None:
    workspace_id = uuid4()
    document_id = uuid4()
    session = AsyncMock()
    user = MagicMock(id=uuid4())

    job_repo = AsyncMock()
    completed_job = _create_mock_job(workspace_id, document_id, JobStatus.COMPLETED)
    job_repo.get_by_id.return_value = completed_job

    with (
        patch("app.api.v1.document_jobs.DocumentProcessingJobRepository", return_value=job_repo),
    ):
        from app.api.v1.document_jobs import cancel_document_job

        with pytest.raises(InvalidJobStatusForCancelError):
            await cancel_document_job(workspace_id, completed_job.id, session, user)


@pytest.mark.asyncio
async def test_cross_workspace_access_returns_not_found() -> None:
    workspace_id = uuid4()
    other_workspace_id = uuid4()
    document_id = uuid4()
    session = AsyncMock()

    job_repo = AsyncMock()
    other_job = _create_mock_job(other_workspace_id, document_id, JobStatus.QUEUED)
    job_repo.get_by_id.return_value = other_job

    with (
        patch("app.api.v1.document_jobs.DocumentProcessingJobRepository", return_value=job_repo),
    ):
        from app.api.v1.document_jobs import get_document_job

        with pytest.raises(DocumentProcessingJobNotFoundError):
            await get_document_job(workspace_id, other_job.id, session)
