from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.identity import (
    AuditEvent,
    InvitationStatus,
    MembershipStatus,
    User,
    WorkspaceInvitation,
    WorkspaceMembership,
    WorkspaceRole,
)
from app.models.workspace import Workspace


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_subject(self, subject: str) -> User | None:
        return await self.session.scalar(
            select(User).where(User.external_subject == subject)
        )

    async def get_by_email(self, email: str) -> User | None:
        return await self.session.scalar(select(User).where(User.email == email))

    async def create(self, **values: object) -> User:
        user = User(**values)
        self.session.add(user)
        await self.session.flush()
        return user


class MembershipRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        *,
        workspace_id: UUID,
        user_id: UUID,
        role: WorkspaceRole,
        status: MembershipStatus,
        invited_by_user_id: UUID | None = None,
        joined_at: datetime | None = None,
    ) -> WorkspaceMembership:
        membership = WorkspaceMembership(
            workspace_id=workspace_id,
            user_id=user_id,
            role=role,
            status=status,
            invited_by_user_id=invited_by_user_id,
            joined_at=joined_at,
        )
        self.session.add(membership)
        await self.session.flush()
        return membership

    async def get(
        self, workspace_id: UUID, user_id: UUID
    ) -> WorkspaceMembership | None:
        return await self.session.scalar(
            select(WorkspaceMembership).where(
                WorkspaceMembership.workspace_id == workspace_id,
                WorkspaceMembership.user_id == user_id,
            )
        )

    async def get_by_id(self, membership_id: UUID) -> WorkspaceMembership | None:
        return await self.session.get(WorkspaceMembership, membership_id)

    async def list_for_user(
        self, user_id: UUID, *, active_only: bool = True
    ) -> list[tuple[WorkspaceMembership, Workspace]]:
        statement = (
            select(WorkspaceMembership, Workspace)
            .join(Workspace, Workspace.id == WorkspaceMembership.workspace_id)
            .where(WorkspaceMembership.user_id == user_id)
            .order_by(Workspace.name)
        )
        if active_only:
            statement = statement.where(
                WorkspaceMembership.status == MembershipStatus.ACTIVE
            )
        rows = await self.session.execute(statement)
        return list(rows.tuples())

    async def list_for_workspace(
        self, workspace_id: UUID, *, limit: int, offset: int
    ) -> tuple[list[tuple[WorkspaceMembership, User]], int]:
        statement = (
            select(WorkspaceMembership, User)
            .join(User, User.id == WorkspaceMembership.user_id)
            .where(WorkspaceMembership.workspace_id == workspace_id)
            .order_by(WorkspaceMembership.created_at)
            .limit(limit)
            .offset(offset)
        )
        rows = await self.session.execute(statement)
        total = await self.session.scalar(
            select(func.count())
            .select_from(WorkspaceMembership)
            .where(WorkspaceMembership.workspace_id == workspace_id)
        )
        return list(rows.tuples()), total or 0

    async def active_owner_count(self, workspace_id: UUID) -> int:
        value = await self.session.scalar(
            select(func.count())
            .select_from(WorkspaceMembership)
            .where(
                WorkspaceMembership.workspace_id == workspace_id,
                WorkspaceMembership.role == WorkspaceRole.OWNER,
                WorkspaceMembership.status == MembershipStatus.ACTIVE,
            )
        )
        return value or 0

    async def lock_workspace_memberships(self, workspace_id: UUID) -> None:
        await self.session.execute(
            select(WorkspaceMembership.id)
            .where(WorkspaceMembership.workspace_id == workspace_id)
            .with_for_update()
        )


class InvitationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def pending_for_email(
        self, workspace_id: UUID, email: str
    ) -> WorkspaceInvitation | None:
        return await self.session.scalar(
            select(WorkspaceInvitation).where(
                WorkspaceInvitation.workspace_id == workspace_id,
                WorkspaceInvitation.email == email,
                WorkspaceInvitation.status == InvitationStatus.PENDING,
            )
        )

    async def get_by_token_hash(self, token_hash: str) -> WorkspaceInvitation | None:
        return await self.session.scalar(
            select(WorkspaceInvitation).where(
                WorkspaceInvitation.token_hash == token_hash
            )
        )

    async def get_by_id(self, invitation_id: UUID) -> WorkspaceInvitation | None:
        return await self.session.get(WorkspaceInvitation, invitation_id)

    async def list_for_workspace(self, workspace_id: UUID) -> list[WorkspaceInvitation]:
        rows = await self.session.scalars(
            select(WorkspaceInvitation)
            .where(WorkspaceInvitation.workspace_id == workspace_id)
            .order_by(WorkspaceInvitation.created_at.desc())
        )
        return list(rows)


class AuditRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, event: AuditEvent) -> None:
        self.session.add(event)
        await self.session.flush()

    async def list_for_workspace(
        self, workspace_id: UUID, *, limit: int, offset: int
    ) -> list[AuditEvent]:
        rows = await self.session.scalars(
            select(AuditEvent)
            .where(AuditEvent.workspace_id == workspace_id)
            .order_by(AuditEvent.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(rows)
