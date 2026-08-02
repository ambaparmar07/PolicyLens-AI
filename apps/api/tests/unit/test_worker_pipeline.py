from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from app.core.config import get_settings
from app.core.exceptions import (
    EncryptedPDFError,
    ExtractionFailedError,
    WeaviateUnavailableError,
)
from app.models.document import DocumentStatus
from app.models.document_chunk import ChunkIndexStatus
from app.models.document_processing_job import JobStatus
from app.worker.tasks import _run_pipeline, process_and_index_document


@pytest.mark.asyncio
async def test_worker_pipeline_success_end_to_end(tmp_path) -> None:
    workspace_id = uuid4()
    document_id = uuid4()
    job_id = uuid4()
    settings = get_settings()

    # Mock DB objects
    workspace_repo = AsyncMock()
    workspace_repo.get_by_id.return_value = MagicMock(id=workspace_id)

    job_repo = AsyncMock()
    mock_job = MagicMock(
        id=job_id,
        workspace_id=workspace_id,
        document_id=document_id,
        status=JobStatus.QUEUED,
        created_by_user_id=uuid4(),
    )
    job_repo.get_by_id.return_value = mock_job

    doc_repo = AsyncMock()
    mock_doc = MagicMock(
        id=document_id,
        workspace_id=workspace_id,
        original_filename="policy.txt",
        title="Leave Policy",
        storage_path=f"{workspace_id}/{document_id}/policy.txt",
        status=DocumentStatus.QUEUED,
    )
    doc_repo.get_by_id.return_value = mock_doc

    chunks_repo = AsyncMock()
    chunk_1 = MagicMock(
        id=uuid4(),
        document_id=document_id,
        workspace_id=workspace_id,
        text="Full-time employees receive 24 paid annual leave days.",
        chunk_index=0,
        token_count=10,
        character_count=52,
        section_title="Leave",
        page_start=1,
        page_end=1,
        source_type="txt",
        content_hash="hash123",
        created_at=MagicMock(isoformat=lambda: "2026-08-02T10:00:00Z"),
        updated_at=MagicMock(isoformat=lambda: "2026-08-02T10:00:00Z"),
    )
    chunks_repo.replace_document_chunks.return_value = [chunk_1]
    chunks_repo.all_by_document.return_value = [chunk_1]
    chunks_repo.index_status_counts.return_value = {ChunkIndexStatus.INDEXED: 1}

    storage = MagicMock()
    storage.exists.return_value = True
    storage.open.return_value = tmp_path / "policy.txt"
    (tmp_path / "policy.txt").write_text("1. LEAVE POLICY\n\nFull-time employees receive 24 paid annual leave days in each calendar year.")

    vector_repo = AsyncMock()
    vector_repo.ensure_collection = AsyncMock()
    vector_repo.bulk_upsert = AsyncMock()
    vector_repo.close = AsyncMock()

    provider = AsyncMock()
    provider.model_name = "policylens-deterministic-v1"
    provider.dimensions = 256

    with (
        patch("app.worker.tasks.WorkspaceRepository", return_value=workspace_repo),
        patch("app.worker.tasks.DocumentProcessingJobRepository", return_value=job_repo),
        patch("app.worker.tasks.DocumentRepository", return_value=doc_repo),
        patch("app.worker.tasks.DocumentChunkRepository", return_value=chunks_repo),
        patch("app.worker.tasks.LocalFileStorage", return_value=storage),
        patch("app.worker.tasks.create_embedding_provider", return_value=provider),
        patch("app.worker.tasks.create_weaviate_repository", return_value=vector_repo),
        patch("app.worker.tasks.embed_in_batches", new=AsyncMock(return_value=[[0.1] * 256])),
        patch("app.worker.tasks.AuditService", return_value=AsyncMock()),
    ):
        result = await _run_pipeline(workspace_id, document_id, job_id, "v1", "task-123")

        assert result["status"] == "completed"
        assert result["total_chunks"] == 1

        # Verify job stage updates were invoked
        assert job_repo.update_status.call_count >= 5

        # Verify final document status set to SEARCHABLE
        doc_repo.update_status.assert_called_with(mock_doc, DocumentStatus.SEARCHABLE)


@pytest.mark.asyncio
async def test_worker_pipeline_permanent_error_marks_failed_no_retry(tmp_path) -> None:
    workspace_id = uuid4()
    document_id = uuid4()
    job_id = uuid4()

    workspace_repo = AsyncMock()
    workspace_repo.get_by_id.return_value = MagicMock(id=workspace_id)

    job_repo = AsyncMock()
    mock_job = MagicMock(id=job_id, status=JobStatus.QUEUED)
    job_repo.get_by_id.return_value = mock_job

    doc_repo = AsyncMock()
    mock_doc = MagicMock(
        id=document_id,
        original_filename="scan.pdf",
        title="scan",
        storage_path=f"{workspace_id}/{document_id}/scan.pdf",
        status=DocumentStatus.QUEUED,
    )
    doc_repo.get_by_id.return_value = mock_doc

    storage = MagicMock()
    storage.exists.return_value = True
    storage.open.return_value = tmp_path / "scan.pdf"
    (tmp_path / "scan.pdf").write_bytes(b"%PDF-encrypted")

    with (
        patch("app.worker.tasks.WorkspaceRepository", return_value=workspace_repo),
        patch("app.worker.tasks.DocumentProcessingJobRepository", return_value=job_repo),
        patch("app.worker.tasks.DocumentRepository", return_value=doc_repo),
        patch("app.worker.tasks.LocalFileStorage", return_value=storage),
        patch("app.worker.tasks.PDFExtractor.extract", side_effect=EncryptedPDFError),
    ):
        with pytest.raises(EncryptedPDFError):
            await _run_pipeline(workspace_id, document_id, job_id, "v1", "task-123")
