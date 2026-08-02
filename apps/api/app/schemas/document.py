from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.document import DocumentStatus
from app.schemas.validators import (
    validate_filename,
    validate_non_blank,
    validate_required_update,
)


class DocumentCreate(BaseModel):
    original_filename: str = Field(min_length=1, max_length=255)
    title: str = Field(min_length=1, max_length=255)
    file_extension: str | None = Field(default=None, max_length=20)
    mime_type: str | None = Field(default=None, max_length=150)
    storage_path: str | None = Field(default=None, max_length=1024)
    checksum: str | None = Field(default=None, min_length=1, max_length=128)
    page_count: int | None = Field(default=None, ge=0)
    chunk_count: int = Field(default=0, ge=0)
    file_size_bytes: int | None = Field(default=None, ge=0)

    _validate_filename = field_validator("original_filename")(validate_filename)
    _validate_title = field_validator("title")(validate_non_blank)


class DocumentUpdate(BaseModel):
    original_filename: str | None = Field(default=None, min_length=1, max_length=255)
    title: str | None = Field(default=None, min_length=1, max_length=255)
    file_extension: str | None = Field(default=None, max_length=20)
    mime_type: str | None = Field(default=None, max_length=150)
    storage_path: str | None = Field(default=None, max_length=1024)
    checksum: str | None = Field(default=None, min_length=1, max_length=128)
    page_count: int | None = Field(default=None, ge=0)
    chunk_count: int | None = Field(default=None, ge=0)
    file_size_bytes: int | None = Field(default=None, ge=0)

    _validate_filename = field_validator("original_filename")(validate_filename)
    _validate_title = field_validator("title")(validate_required_update)


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    original_filename: str
    title: str
    file_extension: str | None
    mime_type: str | None
    storage_path: str | None
    checksum: str | None
    status: DocumentStatus
    page_count: int | None
    chunk_count: int
    file_size_bytes: int | None
    error_message: str | None
    processing_started_at: datetime | None
    processing_completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class DocumentListResponse(BaseModel):
    items: list[DocumentResponse]
    total: int
    limit: int
    offset: int
