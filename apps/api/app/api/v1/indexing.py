from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.dependencies import DatabaseSession
from app.auth.dependencies import authorize_workspace_route
from app.core.config import get_settings
from app.embeddings.factory import create_embedding_provider
from app.schemas.indexing import (
    DocumentIndexingResponse,
    DocumentIndexStatusResponse,
    IndexDocumentRequest,
)
from app.services.document_indexing import DocumentIndexingService
from app.vectorstore.factory import create_weaviate_repository

router = APIRouter(
    prefix="/workspaces/{workspace_id}/documents/{document_id}",
    dependencies=[Depends(authorize_workspace_route)],
)


def _service(session: DatabaseSession) -> DocumentIndexingService:
    settings = get_settings()
    return DocumentIndexingService(
        session,
        create_embedding_provider(settings),
        create_weaviate_repository(settings),
        settings,
    )


@router.post("/index", response_model=DocumentIndexingResponse)
async def index_document(
    workspace_id: UUID,
    document_id: UUID,
    payload: IndexDocumentRequest,
    session: DatabaseSession,
) -> DocumentIndexingResponse:
    service = _service(session)
    try:
        result = await service.index(
            workspace_id,
            document_id,
            force=payload.force,
        )
        return DocumentIndexingResponse.model_validate(result, from_attributes=True)
    finally:
        await service.close()


@router.post("/reindex", response_model=DocumentIndexingResponse)
async def reindex_document(
    workspace_id: UUID,
    document_id: UUID,
    session: DatabaseSession,
) -> DocumentIndexingResponse:
    service = _service(session)
    try:
        result = await service.index(workspace_id, document_id, force=True)
        return DocumentIndexingResponse.model_validate(result, from_attributes=True)
    finally:
        await service.close()


@router.get("/index-status", response_model=DocumentIndexStatusResponse)
async def get_index_status(
    workspace_id: UUID,
    document_id: UUID,
    session: DatabaseSession,
) -> DocumentIndexStatusResponse:
    service = _service(session)
    try:
        return DocumentIndexStatusResponse.model_validate(
            await service.status(workspace_id, document_id)
        )
    finally:
        await service.close()
