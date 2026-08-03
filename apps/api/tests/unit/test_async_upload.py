from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from app.core.config import get_settings
from app.models.document import DocumentStatus
from app.models.document_outbox import OutboxStatus
from app.models.document_processing_job import JobStatus, JobType
from app.services.document_upload import DocumentUploadService
from app.storage.local import LocalFileStorage


@pytest.mark.asyncio
async def test_upload_creates_document_job_and_outbox_atomically(tmp_path) -> None:
    workspace_id = uuid4()
    user_id = uuid4()
    settings = get_settings()
    storage = LocalFileStorage(tmp_path)

    # Mock database repositories
    session = AsyncMock()

    workspace_repo = AsyncMock()
    workspace_repo.get_by_id.return_value = MagicMock(id=workspace_id)

    document_repo = AsyncMock()
    document_repo.find_by_checksum.return_value = None

    created_document = MagicMock(
        id=uuid4(),
        workspace_id=workspace_id,
        original_filename="leave.txt",
        title="leave",
        status=DocumentStatus.QUEUED,
    )
    document_repo.create.return_value = created_document

    job_repo = AsyncMock()
    created_job = MagicMock(
        id=uuid4(),
        workspace_id=workspace_id,
        document_id=created_document.id,
        status=JobStatus.QUEUED,
        job_type=JobType.PROCESS_AND_INDEX,
    )
    job_repo.create.return_value = created_job

    outbox_repo = AsyncMock()
    created_outbox = MagicMock(
        id=uuid4(),
        workspace_id=workspace_id,
        document_id=created_document.id,
        job_id=created_job.id,
        event_type="document.upload",
        payload_json={
            "workspace_id": str(workspace_id),
            "document_id": str(created_document.id),
            "job_id": str(created_job.id),
            "processing_version": "v1",
        },
        status=OutboxStatus.PENDING,
    )
    outbox_repo.create.return_value = created_outbox

    file_mock = AsyncMock()
    file_mock.filename = "leave.txt"
    file_mock.content_type = "text/plain"

    async def read_mock(size):
        if not hasattr(read_mock, "done"):
            read_mock.done = True
            return b"Annual leave policy content text"
        return b""

    file_mock.read = read_mock

    with (
        patch("app.services.document_upload.WorkspaceRepository", return_value=workspace_repo),
        patch("app.services.document_upload.DocumentRepository", return_value=document_repo),
        patch(
            "app.services.document_upload.DocumentProcessingJobRepository", return_value=job_repo
        ),
        patch("app.services.document_upload.DocumentOutboxRepository", return_value=outbox_repo),
        patch("app.services.document_upload.OutboxDispatcher") as dispatcher_cls,
    ):
        dispatcher_instance = AsyncMock()
        dispatcher_cls.return_value = dispatcher_instance

        service = DocumentUploadService(session, storage, settings)
        result = await service.upload(
            workspace_id,
            file_mock,
            title="Leave Policy",
            created_by_user_id=user_id,
        )

        assert result.document == created_document
        assert result.job == created_job

        # Verify Document record was created with QUEUED status
        document_repo.create.assert_called_once()
        create_args = document_repo.create.call_args[0][1]
        assert create_args["status"] == DocumentStatus.QUEUED

        # Verify Job record was created with QUEUED status
        job_repo.create.assert_called_once()
        job_args = job_repo.create.call_args[0][0]
        assert job_args["status"] == JobStatus.QUEUED
        assert job_args["job_type"] == JobType.PROCESS_AND_INDEX

        # Verify Outbox event was created with identifiers only
        outbox_repo.create.assert_called_once()
        outbox_kwargs = outbox_repo.create.call_args.kwargs
        payload = outbox_kwargs["payload_json"]
        assert set(payload.keys()) == {
            "workspace_id",
            "document_id",
            "job_id",
            "processing_version",
        }
        assert "text" not in payload
        assert "content" not in payload

        # Verify commit happened before dispatch
        session.commit.assert_called_once()
        dispatcher_instance.dispatch.assert_called_once_with(created_outbox)
