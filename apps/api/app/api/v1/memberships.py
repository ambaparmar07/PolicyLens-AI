from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.dependencies import DatabaseSession
from app.auth.dependencies import require_workspace_permission
from app.auth.permissions import Permission
from app.core.config import get_settings
from app.models.identity import WorkspaceMembership
from app.schemas.identity import (
    MembershipListResponse,
    MembershipResponse,
    MembershipUpdate,
)
from app.services.audit import AuditService
from app.services.membership import MembershipService

router = APIRouter(prefix="/workspaces/{workspace_id}/members")
ManageMembers = Annotated[
    WorkspaceMembership,
    Depends(require_workspace_permission(Permission.WORKSPACE_MANAGE_MEMBERS)),
]


@router.get("", response_model=MembershipListResponse)
async def list_members(
    workspace_id: UUID,
    session: DatabaseSession,
    _access: ManageMembers,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> MembershipListResponse:
    items, total = await MembershipService(session).list(
        workspace_id, limit=limit, offset=offset
    )
    return MembershipListResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/{membership_id}", response_model=MembershipResponse)
async def get_member(
    workspace_id: UUID,
    membership_id: UUID,
    session: DatabaseSession,
    _access: ManageMembers,
) -> MembershipResponse:
    return await MembershipService(session).get(workspace_id, membership_id)


@router.patch("/{membership_id}", response_model=MembershipResponse)
async def update_member(
    workspace_id: UUID,
    membership_id: UUID,
    payload: MembershipUpdate,
    session: DatabaseSession,
    access: ManageMembers,
) -> MembershipResponse:
    result = await MembershipService(session).update(
        workspace_id, membership_id, payload, access
    )
    await AuditService(session, get_settings()).record(
        action="membership.update",
        resource_type="workspace_membership",
        resource_id=membership_id,
        workspace_id=workspace_id,
        actor_user_id=access.user_id,
        outcome="success",
        metadata={
            "role": result.role.value,
            "status": result.status.value,
        },
    )
    await session.commit()
    return result


@router.delete("/{membership_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    workspace_id: UUID,
    membership_id: UUID,
    session: DatabaseSession,
    access: ManageMembers,
) -> Response:
    await MembershipService(session).remove(workspace_id, membership_id, access)
    await AuditService(session, get_settings()).record(
        action="membership.remove",
        resource_type="workspace_membership",
        resource_id=membership_id,
        workspace_id=workspace_id,
        actor_user_id=access.user_id,
        outcome="success",
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
