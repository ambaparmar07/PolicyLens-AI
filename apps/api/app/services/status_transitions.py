from app.core.exceptions import InvalidDocumentStatusTransitionError
from app.models.document import DocumentStatus
from app.models.document_processing_job import JobStatus

ALLOWED_STATUS_TRANSITIONS: dict[DocumentStatus, frozenset[DocumentStatus]] = {
    DocumentStatus.UPLOADED: frozenset(
        {
            DocumentStatus.QUEUED,
            DocumentStatus.PROCESSING,
            DocumentStatus.FAILED,
            DocumentStatus.DELETED,
        }
    ),
    DocumentStatus.QUEUED: frozenset(
        {
            DocumentStatus.PROCESSING,
            DocumentStatus.FAILED,
            DocumentStatus.DELETED,
        }
    ),
    DocumentStatus.PROCESSING: frozenset(
        {
            DocumentStatus.READY,
            DocumentStatus.SEARCHABLE,
            DocumentStatus.FAILED,
            DocumentStatus.DELETED,
        }
    ),
    DocumentStatus.READY: frozenset(
        {
            DocumentStatus.PROCESSING,
            DocumentStatus.SEARCHABLE,
            DocumentStatus.DELETED,
        }
    ),
    DocumentStatus.SEARCHABLE: frozenset(
        {
            DocumentStatus.PROCESSING,
            DocumentStatus.READY,
            DocumentStatus.DELETED,
        }
    ),
    DocumentStatus.FAILED: frozenset(
        {
            DocumentStatus.QUEUED,
            DocumentStatus.PROCESSING,
            DocumentStatus.DELETED,
        }
    ),
    DocumentStatus.DELETED: frozenset(),
}

ALLOWED_JOB_STATUS_TRANSITIONS: dict[JobStatus, frozenset[JobStatus]] = {
    JobStatus.QUEUED: frozenset(
        {
            JobStatus.VALIDATING,
            JobStatus.EXTRACTING,
            JobStatus.RETRYING,
            JobStatus.CANCELLED,
            JobStatus.FAILED,
        }
    ),
    JobStatus.VALIDATING: frozenset(
        {
            JobStatus.EXTRACTING,
            JobStatus.RETRYING,
            JobStatus.CANCELLED,
            JobStatus.FAILED,
        }
    ),
    JobStatus.EXTRACTING: frozenset(
        {
            JobStatus.CHUNKING,
            JobStatus.RETRYING,
            JobStatus.CANCELLED,
            JobStatus.FAILED,
        }
    ),
    JobStatus.CHUNKING: frozenset(
        {
            JobStatus.EMBEDDING,
            JobStatus.RETRYING,
            JobStatus.CANCELLED,
            JobStatus.FAILED,
        }
    ),
    JobStatus.EMBEDDING: frozenset(
        {
            JobStatus.INDEXING,
            JobStatus.RETRYING,
            JobStatus.CANCELLED,
            JobStatus.FAILED,
        }
    ),
    JobStatus.INDEXING: frozenset(
        {
            JobStatus.VERIFYING,
            JobStatus.RETRYING,
            JobStatus.CANCELLED,
            JobStatus.FAILED,
        }
    ),
    JobStatus.VERIFYING: frozenset(
        {
            JobStatus.COMPLETED,
            JobStatus.RETRYING,
            JobStatus.CANCELLED,
            JobStatus.FAILED,
        }
    ),
    JobStatus.RETRYING: frozenset(
        {
            JobStatus.VALIDATING,
            JobStatus.EXTRACTING,
            JobStatus.EMBEDDING,
            JobStatus.INDEXING,
            JobStatus.CANCELLED,
            JobStatus.FAILED,
        }
    ),
    JobStatus.COMPLETED: frozenset(),
    JobStatus.FAILED: frozenset({JobStatus.QUEUED}),
    JobStatus.CANCELLED: frozenset({JobStatus.QUEUED}),
}


def validate_status_transition(
    current: DocumentStatus,
    requested: DocumentStatus,
) -> None:
    if requested not in ALLOWED_STATUS_TRANSITIONS[current]:
        raise InvalidDocumentStatusTransitionError(current.value, requested.value)


def validate_job_status_transition(
    current: JobStatus,
    requested: JobStatus,
) -> None:
    if current != requested and requested not in ALLOWED_JOB_STATUS_TRANSITIONS[current]:
        raise InvalidDocumentStatusTransitionError(current.value, requested.value)

