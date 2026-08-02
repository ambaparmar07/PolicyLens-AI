from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.invitations import InvitationDeliveryProvider
from app.auth.permissions import ROLE_RANK, permissions_for_role
from app.core.config import Settings
from app.core.exceptions import (
    DuplicateInvitationError,
    FinalWorkspaceOwnerError,
    InvalidRoleTransitionError,
    InvitationAlreadyAcceptedError,
    InvitationEmailMismatchError,
    InvitationExpiredError,
    InvitationNotFoundError,
    InvitationRevokedError,
    MembershipNotFoundError,
    PermissionDeniedError,
)
from app.models.identity import (
    InvitationStatus,
    MembershipStatus,
    User,
    WorkspaceInvitation,
    WorkspaceMembership,
    WorkspaceRole,
)
from app.repositories.identity import (
    InvitationRepository,
    MembershipRepository,
    UserRepository,
)
from app.schemas.identity import (
    InvitationResponse,
    MembershipResponse,
    MembershipUpdate,
    UserSummary,
)
from app.services.identity import normalize_email


def hash_invitation_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def invitation_is_expired(invitation: WorkspaceInvitation) -> bool:
    return invitation.expires_at <= datetime.now(UTC)


MEMBERSHIP_TRANSITIONS: dict[MembershipStatus, frozenset[MembershipStatus]] = {
    MembershipStatus.INVITED: frozenset(
        {MembershipStatus.ACTIVE, MembershipStatus.REMOVED}
    ),
    MembershipStatus.ACTIVE: frozenset(
        {MembershipStatus.ACTIVE, MembershipStatus.SUSPENDED, MembershipStatus.REMOVED}
    ),
    MembershipStatus.SUSPENDED: frozenset(
        {MembershipStatus.ACTIVE, MembershipStatus.SUSPENDED, MembershipStatus.REMOVED}
    ),
    MembershipStatus.REMOVED: frozenset({MembershipStatus.REMOVED}),
}


def validate_membership_transition(
    current: MembershipStatus, requested: MembershipStatus
) -> None:
    if requested not in MEMBERSHIP_TRANSITIONS[current]:
        raise InvalidRoleTransitionError


def membership_response(
    membership: WorkspaceMembership,
    user: User,
    *,
    workspace_name: str | None = None,
    workspace_slug: str | None = None,
) -> MembershipResponse:
    return MembershipResponse(
        id=membership.id,
        workspace_id=membership.workspace_id,
        workspace_name=workspace_name,
        workspace_slug=workspace_slug,
        user=UserSummary.model_validate(user),
        role=membership.role,
        status=membership.status,
        permissions=sorted(permissions_for_role(membership.role), key=str),
        joined_at=membership.joined_at,
        created_at=membership.created_at,
        updated_at=membership.updated_at,
    )


class MembershipService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._memberships = MembershipRepository(session)

    async def list(
        self, workspace_id: UUID, *, limit: int, offset: int
    ) -> tuple[list[MembershipResponse], int]:
        rows, total = await self._memberships.list_for_workspace(
            workspace_id, limit=limit, offset=offset
        )
        return [membership_response(item, user) for item, user in rows], total

    async def get(self, workspace_id: UUID, membership_id: UUID) -> MembershipResponse:
        rows, _ = await self._memberships.list_for_workspace(
            workspace_id, limit=1000, offset=0
        )
        for membership, user in rows:
            if membership.id == membership_id:
                return membership_response(membership, user)
        raise MembershipNotFoundError

    async def update(
        self,
        workspace_id: UUID,
        membership_id: UUID,
        payload: MembershipUpdate,
        actor_membership: WorkspaceMembership,
    ) -> MembershipResponse:
        target = await self._memberships.get_by_id(membership_id)
        if target is None or target.workspace_id != workspace_id:
            raise MembershipNotFoundError
        if (
            actor_membership.role != WorkspaceRole.OWNER
            and ROLE_RANK[target.role] >= ROLE_RANK[actor_membership.role]
        ):
            raise PermissionDeniedError
        requested_role = payload.role or target.role
        requested_status = payload.status or target.status
        validate_membership_transition(target.status, requested_status)
        if requested_role == WorkspaceRole.OWNER and actor_membership.role != WorkspaceRole.OWNER:
            raise InvalidRoleTransitionError
        if (
            actor_membership.role != WorkspaceRole.OWNER
            and ROLE_RANK[requested_role] >= ROLE_RANK[actor_membership.role]
        ):
            raise PermissionDeniedError
        if target.role == WorkspaceRole.OWNER and (
            requested_role != WorkspaceRole.OWNER
            or requested_status != MembershipStatus.ACTIVE
        ):
            await self._memberships.lock_workspace_memberships(workspace_id)
            if await self._memberships.active_owner_count(workspace_id) <= 1:
                raise FinalWorkspaceOwnerError
        target.role = requested_role
        target.status = requested_status
        if requested_status == MembershipStatus.ACTIVE and target.joined_at is None:
            target.joined_at = datetime.now(UTC)
        await self._session.commit()
        rows, _ = await self._memberships.list_for_workspace(
            workspace_id, limit=1000, offset=0
        )
        user = next(user for item, user in rows if item.id == target.id)
        return membership_response(target, user)

    async def remove(
        self,
        workspace_id: UUID,
        membership_id: UUID,
        actor_membership: WorkspaceMembership,
    ) -> None:
        await self.update(
            workspace_id,
            membership_id,
            MembershipUpdate(status=MembershipStatus.REMOVED),
            actor_membership,
        )


class InvitationService:
    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        delivery: InvitationDeliveryProvider,
    ) -> None:
        self._session = session
        self._settings = settings
        self._delivery = delivery
        self._invitations = InvitationRepository(session)
        self._memberships = MembershipRepository(session)
        self._users = UserRepository(session)

    async def create(
        self,
        *,
        workspace_id: UUID,
        email: str,
        role: WorkspaceRole,
        invited_by_user_id: UUID,
        actor_membership: WorkspaceMembership,
    ) -> InvitationResponse:
        normalized = normalize_email(email)
        if role == WorkspaceRole.OWNER:
            raise InvalidRoleTransitionError
        if (
            actor_membership.role != WorkspaceRole.OWNER
            and ROLE_RANK[role] >= ROLE_RANK[actor_membership.role]
        ):
            raise PermissionDeniedError
        existing_user = await self._users.get_by_email(normalized)
        if existing_user is not None:
            membership = await self._memberships.get(workspace_id, existing_user.id)
            if membership is not None and membership.status == MembershipStatus.ACTIVE:
                raise InvalidRoleTransitionError
        existing = await self._invitations.pending_for_email(workspace_id, normalized)
        if existing is not None:
            existing.status = InvitationStatus.REVOKED
            await self._session.flush()
        token = secrets.token_urlsafe(self._settings.invitation_token_bytes)
        invitation = WorkspaceInvitation(
            workspace_id=workspace_id,
            email=normalized,
            role=role,
            token_hash=hash_invitation_token(token),
            status=InvitationStatus.PENDING,
            invited_by_user_id=invited_by_user_id,
            expires_at=datetime.now(UTC)
            + timedelta(hours=self._settings.invitation_expiry_hours),
        )
        self._session.add(invitation)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            await self._session.rollback()
            raise DuplicateInvitationError from exc
        base = str(self._settings.invitation_base_url)
        acceptance_url = f"{base}?{urlencode({'token': token})}"
        delivery = await self._delivery.deliver(
            email=normalized, acceptance_url=acceptance_url
        )
        await self._session.commit()
        return self.to_response(invitation, delivery.acceptance_url)

    async def list(self, workspace_id: UUID) -> list[InvitationResponse]:
        invitations = await self._invitations.list_for_workspace(workspace_id)
        changed = False
        for invitation in invitations:
            if (
                invitation.status == InvitationStatus.PENDING
                and invitation_is_expired(invitation)
            ):
                invitation.status = InvitationStatus.EXPIRED
                changed = True
        if changed:
            await self._session.commit()
        return [self.to_response(item) for item in invitations]

    async def revoke(self, workspace_id: UUID, invitation_id: UUID) -> None:
        invitation = await self._invitations.get_by_id(invitation_id)
        if invitation is None or invitation.workspace_id != workspace_id:
            raise InvitationNotFoundError
        if invitation.status != InvitationStatus.PENDING:
            raise InvalidRoleTransitionError
        invitation.status = InvitationStatus.REVOKED
        await self._session.commit()

    async def accept(self, token: str, user: User) -> WorkspaceMembership:
        invitation = await self._invitations.get_by_token_hash(
            hash_invitation_token(token)
        )
        if invitation is None:
            raise InvitationNotFoundError
        if invitation.status == InvitationStatus.ACCEPTED:
            raise InvitationAlreadyAcceptedError
        if invitation.status == InvitationStatus.REVOKED:
            raise InvitationRevokedError
        if invitation.status == InvitationStatus.EXPIRED or invitation_is_expired(
            invitation
        ):
            invitation.status = InvitationStatus.EXPIRED
            await self._session.commit()
            raise InvitationExpiredError
        if normalize_email(user.email) != invitation.email:
            raise InvitationEmailMismatchError
        membership = await self._memberships.get(invitation.workspace_id, user.id)
        now = datetime.now(UTC)
        if membership is None:
            membership = await self._memberships.create(
                workspace_id=invitation.workspace_id,
                user_id=user.id,
                role=invitation.role,
                status=MembershipStatus.ACTIVE,
                invited_by_user_id=invitation.invited_by_user_id,
                joined_at=now,
            )
        else:
            membership.role = invitation.role
            membership.status = MembershipStatus.ACTIVE
            membership.joined_at = membership.joined_at or now
        invitation.status = InvitationStatus.ACCEPTED
        invitation.accepted_at = now
        await self._session.commit()
        return membership

    @staticmethod
    def to_response(
        invitation: WorkspaceInvitation, acceptance_url: str | None = None
    ) -> InvitationResponse:
        return InvitationResponse(
            id=invitation.id,
            workspace_id=invitation.workspace_id,
            email=invitation.email,
            role=invitation.role,
            status=invitation.status,
            expires_at=invitation.expires_at,
            accepted_at=invitation.accepted_at,
            created_at=invitation.created_at,
            updated_at=invitation.updated_at,
            acceptance_url=acceptance_url,
        )
