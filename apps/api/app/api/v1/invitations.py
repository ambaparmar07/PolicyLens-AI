from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status

from app.api.dependencies import DatabaseSession
from app.auth.dependencies import CurrentUser, require_workspace_permission
from app.auth.invitations import create_invitation_delivery_provider
from app.auth.permissions import Permission
from app.core.config import Settings, get_settings
from app.models.identity import WorkspaceMembership
from app.schemas.identity import (
    InvitationAccept,
    InvitationCreate,
    InvitationListResponse,
    InvitationResponse,
)
from app.services.audit import AuditService
from app.services.membership import InvitationService

router = APIRouter()
ManageMembers = Annotated[
    WorkspaceMembership,
    Depends(require_workspace_permission(Permission.WORKSPACE_MANAGE_MEMBERS)),
]
SettingsDependency = Annotated[Settings, Depends(get_settings)]


def invitation_service(
    session: DatabaseSession, settings: SettingsDependency
) -> InvitationService:
    return InvitationService(
        session, settings, create_invitation_delivery_provider(settings)
    )


@router.post(
    "/workspaces/{workspace_id}/invitations",
    response_model=InvitationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_invitation(
    workspace_id: UUID,
    payload: InvitationCreate,
    user: CurrentUser,
    session: DatabaseSession,
    access: ManageMembers,
    service: Annotated[InvitationService, Depends(invitation_service)],
) -> InvitationResponse:
    invitation = await service.create(
        workspace_id=workspace_id,
        email=str(payload.email),
        role=payload.role,
        invited_by_user_id=user.id,
        actor_membership=access,
    )
    await AuditService(session, get_settings()).record(
        action="invitation.create",
        resource_type="workspace_invitation",
        resource_id=invitation.id,
        workspace_id=workspace_id,
        actor_user_id=user.id,
        outcome="success",
        metadata={"role": invitation.role.value},
    )
    await session.commit()
    return invitation


@router.get(
    "/workspaces/{workspace_id}/invitations",
    response_model=InvitationListResponse,
)
async def list_invitations(
    workspace_id: UUID,
    _access: ManageMembers,
    service: Annotated[InvitationService, Depends(invitation_service)],
) -> InvitationListResponse:
    items = await service.list(workspace_id)
    return InvitationListResponse(items=items, total=len(items))


@router.delete(
    "/workspaces/{workspace_id}/invitations/{invitation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def revoke_invitation(
    workspace_id: UUID,
    invitation_id: UUID,
    user: CurrentUser,
    session: DatabaseSession,
    _access: ManageMembers,
    service: Annotated[InvitationService, Depends(invitation_service)],
) -> Response:
    await service.revoke(workspace_id, invitation_id)
    await AuditService(session, get_settings()).record(
        action="invitation.revoke",
        resource_type="workspace_invitation",
        resource_id=invitation_id,
        workspace_id=workspace_id,
        actor_user_id=user.id,
        outcome="success",
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/invitations/accept", response_model=dict[str, str])
async def accept_invitation(
    payload: InvitationAccept,
    user: CurrentUser,
    session: DatabaseSession,
    service: Annotated[InvitationService, Depends(invitation_service)],
) -> dict[str, str]:
    membership = await service.accept(payload.token, user)
    await AuditService(session, get_settings()).record(
        action="invitation.accept",
        resource_type="workspace_membership",
        resource_id=membership.id,
        workspace_id=membership.workspace_id,
        actor_user_id=user.id,
        outcome="success",
    )
    await session.commit()
    return {
        "workspace_id": str(membership.workspace_id),
        "membership_id": str(membership.id),
        "status": membership.status.value,
    }
