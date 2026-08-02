import pytest

from app.core.exceptions import InvalidDocumentStatusTransitionError
from app.models.document import DocumentStatus
from app.models.document_processing_job import JobStatus
from app.services.status_transitions import (
    ALLOWED_JOB_STATUS_TRANSITIONS,
    ALLOWED_STATUS_TRANSITIONS,
    validate_job_status_transition,
    validate_status_transition,
)


@pytest.mark.parametrize(
    ("current", "requested"),
    [
        (DocumentStatus.UPLOADED, DocumentStatus.QUEUED),
        (DocumentStatus.UPLOADED, DocumentStatus.PROCESSING),
        (DocumentStatus.UPLOADED, DocumentStatus.FAILED),
        (DocumentStatus.QUEUED, DocumentStatus.PROCESSING),
        (DocumentStatus.PROCESSING, DocumentStatus.READY),
        (DocumentStatus.PROCESSING, DocumentStatus.SEARCHABLE),
        (DocumentStatus.READY, DocumentStatus.SEARCHABLE),
        (DocumentStatus.READY, DocumentStatus.PROCESSING),
        (DocumentStatus.SEARCHABLE, DocumentStatus.PROCESSING),
        (DocumentStatus.FAILED, DocumentStatus.QUEUED),
        (DocumentStatus.FAILED, DocumentStatus.PROCESSING),
        (DocumentStatus.FAILED, DocumentStatus.DELETED),
    ],
)
def test_valid_status_transitions(
    current: DocumentStatus,
    requested: DocumentStatus,
) -> None:
    validate_status_transition(current, requested)


@pytest.mark.parametrize(
    ("current", "requested"),
    [
        (DocumentStatus.UPLOADED, DocumentStatus.SEARCHABLE),
        (DocumentStatus.READY, DocumentStatus.FAILED),
        (DocumentStatus.DELETED, DocumentStatus.PROCESSING),
        (DocumentStatus.PROCESSING, DocumentStatus.UPLOADED),
    ],
)
def test_invalid_status_transitions(
    current: DocumentStatus,
    requested: DocumentStatus,
) -> None:
    with pytest.raises(InvalidDocumentStatusTransitionError):
        validate_status_transition(current, requested)


def test_deleted_state_is_terminal() -> None:
    assert not ALLOWED_STATUS_TRANSITIONS[DocumentStatus.DELETED]


@pytest.mark.parametrize(
    ("current", "requested"),
    [
        (JobStatus.QUEUED, JobStatus.VALIDATING),
        (JobStatus.VALIDATING, JobStatus.EXTRACTING),
        (JobStatus.EXTRACTING, JobStatus.CHUNKING),
        (JobStatus.CHUNKING, JobStatus.EMBEDDING),
        (JobStatus.EMBEDDING, JobStatus.INDEXING),
        (JobStatus.INDEXING, JobStatus.VERIFYING),
        (JobStatus.VERIFYING, JobStatus.COMPLETED),
        (JobStatus.EXTRACTING, JobStatus.RETRYING),
        (JobStatus.EXTRACTING, JobStatus.CANCELLED),
        (JobStatus.EXTRACTING, JobStatus.FAILED),
        (JobStatus.RETRYING, JobStatus.EXTRACTING),
        (JobStatus.FAILED, JobStatus.QUEUED),
    ],
)
def test_valid_job_status_transitions(
    current: JobStatus,
    requested: JobStatus,
) -> None:
    validate_job_status_transition(current, requested)


@pytest.mark.parametrize(
    ("current", "requested"),
    [
        (JobStatus.COMPLETED, JobStatus.QUEUED),
        (JobStatus.COMPLETED, JobStatus.EXTRACTING),
        (JobStatus.QUEUED, JobStatus.COMPLETED),
        (JobStatus.CANCELLED, JobStatus.EXTRACTING),
    ],
)
def test_invalid_job_status_transitions(
    current: JobStatus,
    requested: JobStatus,
) -> None:
    with pytest.raises(InvalidDocumentStatusTransitionError):
        validate_job_status_transition(current, requested)


def test_job_completed_state_is_terminal() -> None:
    assert not ALLOWED_JOB_STATUS_TRANSITIONS[JobStatus.COMPLETED]
