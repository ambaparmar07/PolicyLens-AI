from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class VectorChunk:
    chunk_id: UUID
    document_id: UUID
    workspace_id: UUID
    document_title: str
    original_filename: str
    text: str
    section_title: str | None
    page_start: int | None
    page_end: int | None
    chunk_index: int
    token_count: int
    character_count: int
    source_type: str
    content_hash: str
    embedding_model: str
    embedding_version: str
    created_at: datetime
    updated_at: datetime
    vector: list[float]


@dataclass(frozen=True, slots=True)
class VectorSearchHit:
    chunk_id: UUID
    document_id: UUID
    workspace_id: UUID
    document_title: str
    original_filename: str
    text: str
    section_title: str | None
    page_start: int | None
    page_end: int | None
    chunk_index: int
    token_count: int
    character_count: int
    source_type: str
    content_hash: str
    distance: float | None = None
    keyword_score: float | None = None
    hybrid_score: float | None = None
