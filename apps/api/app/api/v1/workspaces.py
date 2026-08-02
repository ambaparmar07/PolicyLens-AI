from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.dependencies import DatabaseSession
from app.auth.dependencies import CurrentUser, require_workspace_permission
from app.auth.permissions import Permission
from app.core.config import get_settings
from app.schemas.workspace import (
    WorkspaceCreate,
    WorkspaceListResponse,
    WorkspaceResponse,
    WorkspaceUpdate,
)
from app.services.audit import AuditService
from app.services.workspace import WorkspaceService
from app.vectorstore.factory import create_weaviate_repository

router = APIRouter(prefix="/workspaces")
PaginationLimit = Annotated[int, Query(ge=1, le=100)]
PaginationOffset = Annotated[int, Query(ge=0)]


@router.post(
    "",
    response_model=WorkspaceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_workspace(
    payload: WorkspaceCreate,
    session: DatabaseSession,
    user: CurrentUser,
) -> WorkspaceResponse:
    workspace = await WorkspaceService(session).create(payload, user)
    await AuditService(session, get_settings()).record(
        action="workspace.create",
        resource_type="workspace",
        outcome="success",
        workspace_id=workspace.id,
        actor_user_id=user.id,
        resource_id=workspace.id,
    )
    await session.commit()
    return WorkspaceResponse.model_validate(workspace)


@router.get("", response_model=WorkspaceListResponse)
async def list_workspaces(
    session: DatabaseSession,
    user: CurrentUser,
    limit: PaginationLimit = 20,
    offset: PaginationOffset = 0,
) -> WorkspaceListResponse:
    items, total = await WorkspaceService(session).list(
        user.id, limit=limit, offset=offset
    )
    return WorkspaceListResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/{workspace_id}", response_model=WorkspaceResponse)
async def get_workspace(
    workspace_id: UUID,
    session: DatabaseSession,
    _access: Annotated[
        object, Depends(require_workspace_permission(Permission.WORKSPACE_READ))
    ],
) -> WorkspaceResponse:
    workspace = await WorkspaceService(session).get(workspace_id)
    return WorkspaceResponse.model_validate(workspace)


@router.patch("/{workspace_id}", response_model=WorkspaceResponse)
async def update_workspace(
    workspace_id: UUID,
    payload: WorkspaceUpdate,
    session: DatabaseSession,
    _access: Annotated[
        object, Depends(require_workspace_permission(Permission.WORKSPACE_UPDATE))
    ],
) -> WorkspaceResponse:
    workspace = await WorkspaceService(session).update(workspace_id, payload)
    return WorkspaceResponse.model_validate(workspace)


@router.delete("/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_workspace(
    workspace_id: UUID,
    session: DatabaseSession,
    _access: Annotated[
        object, Depends(require_workspace_permission(Permission.WORKSPACE_DELETE))
    ],
) -> Response:
    vectors = create_weaviate_repository(get_settings())
    try:
        await WorkspaceService(session, vector_store=vectors).delete(workspace_id)
    finally:
        await vectors.close()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
