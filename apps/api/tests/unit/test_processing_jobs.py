from uuid import uuid4

from app.models.document_outbox import DocumentOutboxEvent, OutboxStatus
from app.models.document_processing_job import (
    ACTIVE_JOB_STATUSES,
    DocumentProcessingJob,
    JobStatus,
    JobType,
)


def test_document_processing_job_instantiation() -> None:
    job_id = uuid4()
    workspace_id = uuid4()
    document_id = uuid4()

    job = DocumentProcessingJob(
        id=job_id,
        workspace_id=workspace_id,
        document_id=document_id,
        job_type=JobType.PROCESS_AND_INDEX,
        status=JobStatus.QUEUED,
        current_stage="queued",
        progress_percent=0,
        attempt_count=0,
        max_attempts=3,
    )

    assert job.id == job_id
    assert job.workspace_id == workspace_id
    assert job.document_id == document_id
    assert job.job_type == JobType.PROCESS_AND_INDEX
    assert job.status == JobStatus.QUEUED
    assert job.current_stage == "queued"
    assert job.progress_percent == 0
    assert job.attempt_count == 0
    assert job.max_attempts == 3
    assert job.status in ACTIVE_JOB_STATUSES


def test_document_outbox_event_instantiation() -> None:
    event_id = uuid4()
    workspace_id = uuid4()
    document_id = uuid4()
    job_id = uuid4()

    event = DocumentOutboxEvent(
        id=event_id,
        workspace_id=workspace_id,
        document_id=document_id,
        job_id=job_id,
        event_type="document.created",
        payload_json={"workspace_id": str(workspace_id), "document_id": str(document_id)},
        status=OutboxStatus.PENDING,
    )

    assert event.id == event_id
    assert event.workspace_id == workspace_id
    assert event.document_id == document_id
    assert event.job_id == job_id
    assert event.event_type == "document.created"
    assert event.status == OutboxStatus.PENDING
    assert event.payload_json["document_id"] == str(document_id)
