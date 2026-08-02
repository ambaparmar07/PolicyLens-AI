from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from app.core.config import get_settings
from app.models.document import DocumentStatus
from app.models.document_dead_letter import DocumentDeadLetter
from app.models.document_processing_job import JobStatus, JobType
from app.services.cleanup import CleanupService
from app.services.job_recovery import JobRecoveryService


@pytest.mark.asyncio
async def test_job_recovery_service_detects_and_retries_stale_job() -> None:
    workspace_id = uuid4()
    document_id = uuid4()
    job_id = uuid4()
    settings = get_settings()

    session = AsyncMock()

    stale_heartbeat = datetime.now(UTC) - timedelta(seconds=1200)
    stale_job = MagicMock(
        id=job_id,
        workspace_id=workspace_id,
        document_id=document_id,
        status=JobStatus.EMBEDDING,
        attempt_count=1,
        max_attempts=3,
        last_heartbeat_at=stale_heartbeat,
    )

    # Mock execute result
    mock_execute = AsyncMock()
    mock_execute.scalars.return_value = [stale_job]
    session.execute.return_value = mock_execute

    job_repo = AsyncMock()
    doc_repo = AsyncMock()
    outbox_repo = AsyncMock()
    dead_repo = AsyncMock()

    with (
        patch("app.services.job_recovery.DocumentProcessingJobRepository", return_value=job_repo),
        patch("app.services.job_recovery.DocumentRepository", return_value=doc_repo),
        patch("app.services.job_recovery.DocumentOutboxRepository", return_value=outbox_repo),
        patch("app.services.job_recovery.DocumentDeadLetterRepository", return_value=dead_repo),
        patch("app.services.job_recovery.AuditService", return_value=AsyncMock()),
        patch("app.services.job_recovery.OutboxDispatcher", return_value=AsyncMock()),
    ):
        service = JobRecoveryService(session, settings)
        res = await service.recover_stale_jobs(stale_timeout_seconds=600)

        assert res.stale_jobs_found == 1
        assert res.jobs_retried == 1
        assert res.jobs_failed == 0
        job_repo.update_status.assert_called_once()
        outbox_repo.create.assert_called_once()


@pytest.mark.asyncio
async def test_job_recovery_service_fails_exhausted_stale_job() -> None:
    workspace_id = uuid4()
    document_id = uuid4()
    job_id = uuid4()
    settings = get_settings()

    session = AsyncMock()

    stale_job = MagicMock(
        id=job_id,
        workspace_id=workspace_id,
        document_id=document_id,
        status=JobStatus.EMBEDDING,
        attempt_count=3,
        max_attempts=3,
        last_heartbeat_at=datetime.now(UTC) - timedelta(seconds=1200),
    )

    mock_execute = AsyncMock()
    mock_execute.scalars.return_value = [stale_job]
    session.execute.return_value = mock_execute

    job_repo = AsyncMock()
    doc_repo = AsyncMock()
    outbox_repo = AsyncMock()
    dead_repo = AsyncMock()

    mock_doc = MagicMock(id=document_id, status=DocumentStatus.PROCESSING)
    doc_repo.get_by_id.return_value = mock_doc

    with (
        patch("app.services.job_recovery.DocumentProcessingJobRepository", return_value=job_repo),
        patch("app.services.job_recovery.DocumentRepository", return_value=doc_repo),
        patch("app.services.job_recovery.DocumentOutboxRepository", return_value=outbox_repo),
        patch("app.services.job_recovery.DocumentDeadLetterRepository", return_value=dead_repo),
        patch("app.services.job_recovery.AuditService", return_value=AsyncMock()),
    ):
        service = JobRecoveryService(session, settings)
        res = await service.recover_stale_jobs(stale_timeout_seconds=600)

        assert res.stale_jobs_found == 1
        assert res.jobs_retried == 0
        assert res.jobs_failed == 1
        job_repo.update_status.assert_called_once()
        doc_repo.update_status.assert_called_once()
        dead_repo.create.assert_called_once()


@pytest.mark.asyncio
async def test_cleanup_service_purges_old_records() -> None:
    session = AsyncMock()
    mock_result = MagicMock(rowcount=5)
    session.execute.return_value = mock_result

    cleanup = CleanupService(session)
    res = await cleanup.run_all(outbox_days=7, cancelled_job_days=14, dead_letter_days=30)

    assert res.outbox_events_purged == 5
    assert res.cancelled_jobs_purged == 5
    assert res.dead_letters_purged == 5
