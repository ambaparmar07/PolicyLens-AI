from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.auth.permissions import Permission
from app.models.identity import (
    InvitationStatus,
    MembershipStatus,
    UserStatus,
    WorkspaceRole,
)


class UserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    display_name: str | None
    avatar_url: str | None
    status: UserStatus


class MembershipResponse(BaseModel):
    id: UUID
    workspace_id: UUID
    workspace_name: str | None = None
    workspace_slug: str | None = None
    user: UserSummary
    role: WorkspaceRole
    status: MembershipStatus
    permissions: list[Permission]
    joined_at: datetime | None
    created_at: datetime
    updated_at: datetime


class MembershipListResponse(BaseModel):
    items: list[MembershipResponse]
    total: int
    limit: int
    offset: int


class MembershipUpdate(BaseModel):
    role: WorkspaceRole | None = None
    status: MembershipStatus | None = None


class CurrentUserResponse(UserSummary):
    memberships: list[MembershipResponse]
    created_at: datetime
    development_auth: bool = False


class InvitationCreate(BaseModel):
    email: EmailStr
    role: WorkspaceRole = WorkspaceRole.MEMBER


class InvitationResponse(BaseModel):
    id: UUID
    workspace_id: UUID
    email: str
    role: WorkspaceRole
    status: InvitationStatus
    expires_at: datetime
    accepted_at: datetime | None
    created_at: datetime
    updated_at: datetime
    acceptance_url: str | None = None


class InvitationListResponse(BaseModel):
    items: list[InvitationResponse]
    total: int


class InvitationAccept(BaseModel):
    token: str = Field(min_length=32, max_length=1024)


class AuditEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID | None
    actor_user_id: UUID | None
    action: str
    resource_type: str
    resource_id: UUID | None
    outcome: str
    metadata_json: dict[str, object]
    request_id: str | None
    created_at: datetime
