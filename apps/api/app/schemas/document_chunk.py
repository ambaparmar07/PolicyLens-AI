from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.document import DocumentStatus
from app.models.document_processing_job import JobStatus
from app.schemas.document import DocumentResponse


class DocumentChunkResponse(BaseModel):

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    chunk_index: int
    text: str
    token_count: int
    character_count: int
    page_start: int | None
    page_end: int | None
    section_title: str | None
    source_type: str
    metadata: dict[str, Any] = Field(validation_alias="metadata_json")
    created_at: datetime


class DocumentChunkListResponse(BaseModel):
    items: list[DocumentChunkResponse]
    total: int
    limit: int
    offset: int


from app.models.document import DocumentStatus
from app.models.document_processing_job import JobStatus


class DocumentUploadResponse(DocumentResponse):
    document_id: UUID
    job_id: UUID
    document_status: DocumentStatus
    job_status: JobStatus
    polling_url: str


class DocumentProcessingResponse(DocumentResponse):
    pass


class DocumentReprocessResponse(DocumentResponse):
    pass

