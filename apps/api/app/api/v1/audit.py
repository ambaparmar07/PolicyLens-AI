from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import DatabaseSession
from app.auth.dependencies import require_workspace_permission
from app.auth.permissions import Permission
from app.repositories.identity import AuditRepository
from app.schemas.identity import AuditEventResponse

router = APIRouter(prefix="/workspaces/{workspace_id}/audit-events")


@router.get(
    "",
    response_model=list[AuditEventResponse],
    dependencies=[
        Depends(require_workspace_permission(Permission.WORKSPACE_MANAGE_SETTINGS))
    ],
)
async def list_audit_events(
    workspace_id: UUID,
    session: DatabaseSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[AuditEventResponse]:
    rows = await AuditRepository(session).list_for_workspace(
        workspace_id, limit=limit, offset=offset
    )
    return [AuditEventResponse.model_validate(item) for item in rows]
