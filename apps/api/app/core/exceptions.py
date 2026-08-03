from typing import Any


class ApplicationError(Exception):
    def __init__(
        self,
        *,
        code: str,
        message: str,
        status_code: int,
        details: Any | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details


class AuthenticationRequiredError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="authentication_required",
            message="Authentication is required",
            status_code=401,
        )


class InvalidTokenError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(code="invalid_token", message="Access token is invalid", status_code=401)


class AuthenticationConfigurationError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="authentication_configuration_error",
            message="Authentication provider is unavailable",
            status_code=503,
        )


class ExpiredTokenError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(code="expired_token", message="Access token has expired", status_code=401)


class UserSuspendedError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="user_suspended", message="This user account is suspended", status_code=403
        )


class UserDeletedError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="user_deleted", message="This user account is unavailable", status_code=403
        )


class WorkspaceMembershipRequiredError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="workspace_membership_required",
            message="Workspace not found",
            status_code=404,
        )


class MembershipSuspendedError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="membership_suspended",
            message="Workspace membership is suspended",
            status_code=403,
        )


class PermissionDeniedError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="permission_denied",
            message="You do not have permission to perform this action",
            status_code=403,
        )


class FinalWorkspaceOwnerError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="final_workspace_owner_protected",
            message="The final active workspace owner cannot be removed, suspended, or demoted",
            status_code=409,
        )


class MembershipNotFoundError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="membership_not_found",
            message="Workspace membership not found",
            status_code=404,
        )


class InvitationNotFoundError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="invitation_not_found", message="Invitation not found", status_code=404
        )


class InvitationExpiredError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="invitation_expired", message="Invitation has expired", status_code=409
        )


class InvitationRevokedError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="invitation_revoked", message="Invitation has been revoked", status_code=409
        )


class InvitationAlreadyAcceptedError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="invitation_already_accepted",
            message="Invitation has already been accepted",
            status_code=409,
        )


class DuplicateInvitationError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="duplicate_invitation",
            message="A pending invitation already exists for this workspace email",
            status_code=409,
        )


class InvitationEmailMismatchError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="invitation_email_mismatch",
            message="Invitation does not belong to the authenticated user",
            status_code=403,
        )


class InvalidRoleTransitionError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="invalid_role_transition",
            message="The requested membership role or status transition is not allowed",
            status_code=409,
        )


class DevelopmentAuthenticationDisabledError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="development_authentication_disabled",
            message="Development authentication is disabled",
            status_code=503,
        )


class WorkspaceNotFoundError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="workspace_not_found",
            message="Workspace not found",
            status_code=404,
        )


class DocumentNotFoundError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="document_not_found",
            message="Document not found",
            status_code=404,
        )


class DuplicateWorkspaceSlugError(ApplicationError):
    def __init__(self, slug: str) -> None:
        super().__init__(
            code="duplicate_workspace_slug",
            message="A workspace with this slug already exists",
            status_code=409,
            details={"slug": slug},
        )


class DuplicateDocumentChecksumError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="duplicate_document_checksum",
            message="An active document with this checksum already exists in the workspace",
            status_code=409,
        )


class InvalidDocumentStatusTransitionError(ApplicationError):
    def __init__(self, current: str, requested: str) -> None:
        super().__init__(
            code="invalid_document_status_transition",
            message=f"Document status cannot transition from {current} to {requested}",
            status_code=409,
            details={"current_status": current, "requested_status": requested},
        )


class WorkspaceDocumentMismatchError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="workspace_document_mismatch",
            message="Document not found",
            status_code=404,
        )


class UnsupportedFileTypeError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="unsupported_file_type",
            message="Only PDF, Markdown, and plain-text files are supported",
            status_code=415,
        )


class MimeTypeMismatchError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="mime_type_mismatch",
            message="The uploaded file content type does not match its extension",
            status_code=415,
        )


class InvalidFilenameError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="invalid_filename",
            message="The uploaded filename is invalid",
            status_code=422,
        )


class EmptyFileError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(code="empty_file", message="The uploaded file is empty", status_code=422)


class FileTooLargeError(ApplicationError):
    def __init__(self, maximum: int) -> None:
        super().__init__(
            code="file_too_large",
            message="The uploaded file exceeds the configured size limit",
            status_code=413,
            details={"maximum_bytes": maximum},
        )


class EncryptedPDFError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="encrypted_pdf",
            message="Password-protected PDFs are not supported",
            status_code=422,
        )


class InvalidPDFError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="invalid_pdf",
            message="The uploaded PDF is structurally invalid or unreadable",
            status_code=422,
        )


class OCRRequiredError(ApplicationError):
    def __init__(self, message: str = "This PDF requires OCR, which is not yet supported") -> None:
        super().__init__(code="ocr_required", message=message, status_code=422)


class PDFPageLimitError(ApplicationError):
    def __init__(self, maximum: int) -> None:
        super().__init__(
            code="pdf_page_limit_exceeded",
            message="The PDF exceeds the configured page limit",
            status_code=422,
            details={"maximum_pages": maximum},
        )


class ExtractedCharacterLimitError(ApplicationError):
    def __init__(self, maximum: int) -> None:
        super().__init__(
            code="extracted_character_limit_exceeded",
            message="Extracted text exceeds the configured character limit",
            status_code=422,
            details={"maximum_characters": maximum},
        )


class ChunkLimitError(ApplicationError):
    def __init__(self, maximum: int) -> None:
        super().__init__(
            code="chunk_limit_exceeded",
            message="Document exceeds the configured chunk limit",
            status_code=422,
            details={"maximum_chunks": maximum},
        )


class ExtractionFailedError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="extraction_failed",
            message="Document text extraction failed",
            status_code=422,
        )


class StoredFileMissingError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="stored_file_missing",
            message="The stored document file could not be found",
            status_code=409,
        )


class DocumentCannotBeReprocessedError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="document_cannot_be_reprocessed",
            message="This document cannot be reprocessed",
            status_code=409,
        )


class ChunkNotFoundError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="chunk_not_found",
            message="Document chunk not found",
            status_code=404,
        )


class DocumentChunkMismatchError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="document_chunk_mismatch",
            message="Chunk not found",
            status_code=404,
        )


class EmbeddingProviderUnavailableError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="embedding_provider_unavailable",
            message="The embedding provider is currently unavailable",
            status_code=503,
        )


class InvalidEmbeddingConfigurationError(ApplicationError):
    def __init__(self, message: str = "Embedding configuration is invalid") -> None:
        super().__init__(
            code="invalid_embedding_configuration",
            message=message,
            status_code=500,
        )


class EmbeddingRequestFailedError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="embedding_request_failed",
            message="The embedding request failed",
            status_code=502,
        )


class EmbeddingDimensionMismatchError(ApplicationError):
    def __init__(self, expected: int) -> None:
        super().__init__(
            code="embedding_dimension_mismatch",
            message="The embedding provider returned an unexpected vector size",
            status_code=502,
            details={"expected_dimensions": expected},
        )


class InvalidEmbeddingResponseError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="invalid_embedding_response",
            message="The embedding provider returned an invalid response",
            status_code=502,
        )


class WeaviateUnavailableError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="weaviate_unavailable",
            message="The vector index is currently unavailable",
            status_code=503,
        )


class WeaviateSchemaMismatchError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="weaviate_schema_mismatch",
            message="The vector index schema is incompatible with this application",
            status_code=500,
        )


class IndexingFailedError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="indexing_failed",
            message="Document indexing failed",
            status_code=502,
        )


class DocumentNotReadyForIndexingError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="document_not_ready_for_indexing",
            message="The document must be ready before it can be indexed",
            status_code=409,
        )


class DocumentHasNoChunksError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="document_has_no_chunks",
            message="The document has no chunks to index",
            status_code=409,
        )


class SearchQueryEmptyError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="search_query_empty",
            message="Search query must not be empty",
            status_code=422,
        )


class SearchQueryTooLongError(ApplicationError):
    def __init__(self, maximum: int) -> None:
        super().__init__(
            code="search_query_too_long",
            message="Search query exceeds the configured length limit",
            status_code=422,
            details={"maximum_characters": maximum},
        )


class InvalidSearchLimitError(ApplicationError):
    def __init__(self, maximum: int) -> None:
        super().__init__(
            code="invalid_search_limit",
            message="Search result limit is invalid",
            status_code=422,
            details={"minimum": 1, "maximum": maximum},
        )


class IndexCleanupFailedError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="index_cleanup_failed",
            message="Vector-index cleanup failed; the requested change was not applied",
            status_code=502,
        )


class DebugEndpointDisabledError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="debug_endpoint_disabled",
            message="Debug endpoints are disabled",
            status_code=404,
        )


class LLMProviderUnavailableError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="llm_provider_unavailable",
            message="The answer-generation provider is currently unavailable",
            status_code=503,
        )


class LLMRequestTimeoutError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="llm_request_timeout",
            message="The answer-generation request timed out",
            status_code=504,
        )


class InvalidLLMConfigurationError(ApplicationError):
    def __init__(self, message: str = "LLM configuration is invalid") -> None:
        super().__init__(code="invalid_llm_configuration", message=message, status_code=500)


class InvalidStructuredResponseError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="invalid_structured_response",
            message="The answer provider returned an invalid structured response",
            status_code=502,
        )


class CitationValidationFailedError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="citation_validation_failed",
            message="The generated answer did not contain valid source citations",
            status_code=502,
        )


class GroundednessValidationFailedError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="groundedness_validation_failed",
            message="The generated answer was not supported by the retrieved evidence",
            status_code=502,
        )


class EvidenceContextTooLargeError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="evidence_context_too_large",
            message="The selected evidence cannot fit in the configured model context",
            status_code=422,
        )


class AnswerGenerationFailedError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="answer_generation_failed",
            message="A grounded answer could not be generated safely",
            status_code=502,
        )


class RepairAttemptFailedError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="repair_attempt_failed",
            message="The generated answer could not be repaired safely",
            status_code=502,
        )


class UnsupportedCitationIDError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="unsupported_citation_id",
            message="The generated answer referenced an unavailable citation",
            status_code=502,
        )


class AnswerNotFoundError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="answer_not_found",
            message="Saved answer not found",
            status_code=404,
        )


class ConversationNotFoundError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="conversation_not_found",
            message="Conversation not found",
            status_code=404,
        )


class ConversationDeletedError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="conversation_deleted",
            message="Deleted conversations cannot accept messages",
            status_code=409,
        )


class ConversationArchivedError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="conversation_archived",
            message="Archived conversations must be reopened before asking a question",
            status_code=409,
        )


class InvalidConversationStatusTransitionError(ApplicationError):
    def __init__(self, current: str, requested: str) -> None:
        super().__init__(
            code="invalid_conversation_status_transition",
            message=f"Conversation status cannot transition from {current} to {requested}",
            status_code=409,
            details={"current_status": current, "requested_status": requested},
        )


class MessageNotFoundError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="message_not_found",
            message="Conversation message not found",
            status_code=404,
        )


class DuplicateIdempotencyKeyError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="duplicate_idempotency_key",
            message="This conversation request is already being processed",
            status_code=409,
        )


class ConversationHistoryTooLargeError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="conversation_history_too_large",
            message="Conversation history exceeds the configured context budget",
            status_code=422,
        )


class ConversationQuestionTooLongError(ApplicationError):
    def __init__(self, maximum: int) -> None:
        super().__init__(
            code="conversation_question_too_long",
            message="Conversation question exceeds the configured length limit",
            status_code=422,
            details={"maximum_characters": maximum},
        )


class ContextResolutionFailedError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="context_resolution_failed",
            message="The follow-up question could not be resolved safely",
            status_code=422,
        )


class InvalidStandaloneQueryError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="invalid_standalone_query",
            message="The resolved retrieval query is invalid",
            status_code=422,
        )


class InvalidConversationDocumentFilterError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="invalid_conversation_document_filter",
            message="A conversation document filter is invalid for this workspace",
            status_code=422,
        )


class ConcurrentMessageConflictError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="concurrent_message_conflict",
            message="Another message is already being processed in this conversation",
            status_code=409,
        )


class ConversationTitleGenerationFailedError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="conversation_title_generation_failed",
            message="A safe conversation title could not be generated",
            status_code=502,
        )


class EvaluationEndpointsDisabledError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="evaluation_endpoints_disabled",
            message="Evaluation endpoints are disabled",
            status_code=404,
        )


class EvaluationRunNotFoundError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="evaluation_run_not_found",
            message="Evaluation run not found",
            status_code=404,
        )


class EvaluationDatasetInvalidError(ApplicationError):
    def __init__(self, errors: list[str]) -> None:
        super().__init__(
            code="evaluation_dataset_invalid",
            message="The golden evaluation dataset is invalid",
            status_code=422,
            details={"errors": errors[:20]},
        )


class EvaluationBaselineRejectedError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="evaluation_baseline_rejected",
            message="Only passed evaluation runs can become the baseline",
            status_code=409,
        )


class DocumentProcessingJobNotFoundError(ApplicationError):
    def __init__(self) -> None:
        super().__init__(
            code="document_processing_job_not_found",
            message="Document processing job not found",
            status_code=404,
        )


class InvalidJobStatusForRetryError(ApplicationError):
    def __init__(self, status: str) -> None:
        super().__init__(
            code="invalid_job_status_for_retry",
            message=f"Only failed or cancelled jobs can be retried (current status: {status})",
            status_code=409,
            details={"current_status": status},
        )


class InvalidJobStatusForCancelError(ApplicationError):
    def __init__(self, status: str) -> None:
        super().__init__(
            code="invalid_job_status_for_cancel",
            message=(
                "Only queued or active processing jobs can be cancelled "
                f"(current status: {status})"
            ),
            status_code=409,
            details={"current_status": status},
        )
