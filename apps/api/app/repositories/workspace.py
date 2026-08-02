from __future__ import annotations

from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.identity import MembershipStatus, WorkspaceMembership
from app.models.workspace import Workspace


class WorkspaceRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, values: dict[str, object]) -> Workspace:
        workspace = Workspace(**values)
        self._session.add(workspace)
        await self._session.flush()
        await self._session.refresh(workspace)
        return workspace

    async def get_by_id(self, workspace_id: UUID) -> Workspace | None:
        return await self._session.get(Workspace, workspace_id)

    async def get_by_slug(self, slug: str) -> Workspace | None:
        result = await self._session.execute(select(Workspace).where(Workspace.slug == slug))
        return result.scalar_one_or_none()

    async def list(self, *, limit: int, offset: int) -> tuple[list[Workspace], int]:
        result = await self._session.execute(
            select(Workspace).order_by(Workspace.created_at.desc()).limit(limit).offset(offset)
        )
        total = await self._session.scalar(select(func.count()).select_from(Workspace))
        return list(result.scalars()), total or 0

    async def list_for_user(
        self, user_id: UUID, *, limit: int, offset: int
    ) -> tuple[list[Workspace], int]:
        membership_filter = (
            WorkspaceMembership.user_id == user_id,
            WorkspaceMembership.status == MembershipStatus.ACTIVE,
        )
        statement = (
            select(Workspace)
            .join(
                WorkspaceMembership,
                WorkspaceMembership.workspace_id == Workspace.id,
            )
            .where(*membership_filter)
            .order_by(Workspace.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(statement)
        total = await self._session.scalar(
            select(func.count())
            .select_from(WorkspaceMembership)
            .where(*membership_filter)
        )
        return list(result.scalars()), total or 0

    async def update(self, workspace: Workspace, values: dict[str, object]) -> Workspace:
        for field, value in values.items():
            setattr(workspace, field, value)
        await self._session.flush()
        await self._session.refresh(workspace)
        return workspace

    async def delete(self, workspace: Workspace) -> None:
        await self._session.execute(delete(Workspace).where(Workspace.id == workspace.id))
