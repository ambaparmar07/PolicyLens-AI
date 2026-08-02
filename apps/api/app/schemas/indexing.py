from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class IndexDocumentRequest(BaseModel):
    force: bool = False


class DocumentIndexingResponse(BaseModel):
    document_id: UUID
    total_chunks: int
    skipped_chunks: int
    embedded_chunks: int
    indexed_chunks: int
    failed_chunks: int
    embedding_model: str
    embedding_dimensions: int


class DocumentIndexStatusResponse(BaseModel):
    document_id: UUID
    total_chunks: int
    pending_chunks: int
    embedding_chunks: int
    indexed_chunks: int
    failed_chunks: int
    embedding_model: str | None
    embedding_dimensions: int | None
    last_indexed_at: datetime | None
    ready_for_search: bool
