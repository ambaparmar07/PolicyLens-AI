from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import DatabaseSession
from app.auth.dependencies import authorize_workspace_route
from app.schemas.document_chunk import DocumentChunkListResponse, DocumentChunkResponse
from app.services.document_chunk import DocumentChunkService

router = APIRouter(
    prefix="/workspaces/{workspace_id}/documents/{document_id}/chunks",
    dependencies=[Depends(authorize_workspace_route)],
)


@router.get("", response_model=DocumentChunkListResponse)
async def list_document_chunks(
    workspace_id: UUID,
    document_id: UUID,
    session: DatabaseSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DocumentChunkListResponse:
    items, total = await DocumentChunkService(session).list(
        workspace_id,
        document_id,
        limit=limit,
        offset=offset,
    )
    return DocumentChunkListResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/{chunk_id}", response_model=DocumentChunkResponse)
async def get_document_chunk(
    workspace_id: UUID,
    document_id: UUID,
    chunk_id: UUID,
    session: DatabaseSession,
) -> DocumentChunkResponse:
    chunk = await DocumentChunkService(session).get(workspace_id, document_id, chunk_id)
    return DocumentChunkResponse.model_validate(chunk)
