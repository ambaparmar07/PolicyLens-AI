from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from fastapi.responses import FileResponse

from app.api.dependencies import DatabaseSession
from app.auth.dependencies import CurrentUser, authorize_workspace_route
from app.core.config import get_settings
from app.models.document import DocumentStatus
from app.schemas.document import (
    DocumentCreate,
    DocumentListResponse,
    DocumentResponse,
    DocumentUpdate,
)
from app.schemas.document_chunk import (
    DocumentReprocessResponse,
    DocumentUploadResponse,
)
from app.services.audit import AuditService
from app.services.document import DocumentService
from app.services.document_processing import DocumentProcessingService
from app.services.document_upload import DocumentUploadService
from app.storage.local import LocalFileStorage
from app.vectorstore.factory import create_weaviate_repository

router = APIRouter(
    prefix="/workspaces/{workspace_id}/documents",
    dependencies=[Depends(authorize_workspace_route)],
)
PaginationLimit = Annotated[int, Query(ge=1, le=100)]
PaginationOffset = Annotated[int, Query(ge=0)]
SearchQuery = Annotated[str | None, Query(min_length=1, max_length=255)]
SortByQuery = Annotated[
    Literal["created_at", "title", "file_size_bytes", "status"],
    Query(alias="sort_by"),
]
OrderQuery = Annotated[Literal["asc", "desc"], Query(alias="order")]


@router.post(
    "/upload",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_document(
    workspace_id: UUID,
    session: DatabaseSession,
    user: CurrentUser,
    file: Annotated[UploadFile, File()],
    title: Annotated[str | None, Form(max_length=255)] = None,
) -> DocumentUploadResponse:
    settings = get_settings()
    document, job = await DocumentUploadService(
        session,
        LocalFileStorage(settings.upload_directory),
        settings,
    ).upload(workspace_id, file, title=title, created_by_user_id=user.id)
    polling_url = f"/api/v1/workspaces/{workspace_id}/document-jobs/{job.id}"
    base_response = DocumentResponse.model_validate(document)
    return DocumentUploadResponse(
        **base_response.model_dump(),
        document_id=document.id,
        job_id=job.id,
        document_status=document.status,
        job_status=job.status,
        polling_url=polling_url,
    )


@router.post(
    "",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_document(
    workspace_id: UUID,
    payload: DocumentCreate,
    session: DatabaseSession,
    user: CurrentUser,
) -> DocumentResponse:
    document = await DocumentService(session).create(
        workspace_id, payload, created_by_user_id=user.id
    )
    return DocumentResponse.model_validate(document)


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    workspace_id: UUID,
    session: DatabaseSession,
    limit: PaginationLimit = 20,
    offset: PaginationOffset = 0,
    document_status: Annotated[DocumentStatus | None, Query(alias="status")] = None,
    search: SearchQuery = None,
    sort_by: SortByQuery = "created_at",
    order: OrderQuery = "desc",
) -> DocumentListResponse:
    items, total = await DocumentService(session).list(
        workspace_id,
        limit=limit,
        offset=offset,
        status=document_status,
        search=search,
        sort_by=sort_by,
        order=order,
    )
    return DocumentListResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(
    workspace_id: UUID,
    document_id: UUID,
    session: DatabaseSession,
) -> DocumentResponse:
    document = await DocumentService(session).get(workspace_id, document_id)
    return DocumentResponse.model_validate(document)


@router.get("/{document_id}/download")
async def download_document(
    workspace_id: UUID,
    document_id: UUID,
    session: DatabaseSession,
) -> FileResponse:
    settings = get_settings()
    service = DocumentService(session, storage=LocalFileStorage(settings.upload_directory))
    document, file_path = await service.get_download_file(workspace_id, document_id)
    return FileResponse(
        path=file_path,
        filename=document.original_filename,
        media_type=document.mime_type or "application/octet-stream",
    )


@router.patch("/{document_id}", response_model=DocumentResponse)
async def update_document(
    workspace_id: UUID,
    document_id: UUID,
    payload: DocumentUpdate,
    session: DatabaseSession,
) -> DocumentResponse:
    document = await DocumentService(session).update(workspace_id, document_id, payload)
    return DocumentResponse.model_validate(document)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    workspace_id: UUID,
    document_id: UUID,
    session: DatabaseSession,
    user: CurrentUser,
) -> Response:
    settings = get_settings()
    vectors = create_weaviate_repository(settings)
    try:
        await DocumentService(
            session,
            storage=LocalFileStorage(settings.upload_directory),
            vector_store=vectors,
        ).soft_delete(workspace_id, document_id)
    finally:
        await vectors.close()
    await AuditService(session, settings).record(
        action="document.delete",
        resource_type="document",
        resource_id=document_id,
        workspace_id=workspace_id,
        actor_user_id=user.id,
        outcome="success",
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{document_id}/reprocess", response_model=DocumentReprocessResponse)
async def reprocess_document(
    workspace_id: UUID,
    document_id: UUID,
    session: DatabaseSession,
) -> DocumentReprocessResponse:
    settings = get_settings()
    vectors = create_weaviate_repository(settings)
    try:
        await DocumentService(session).get(workspace_id, document_id)
        await vectors.delete_document(document_id)
        document = await DocumentProcessingService(
            session,
            LocalFileStorage(settings.upload_directory),
            settings,
        ).process(workspace_id, document_id)
    finally:
        await vectors.close()
    return DocumentReprocessResponse.model_validate(document)
