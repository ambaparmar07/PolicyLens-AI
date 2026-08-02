from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import DuplicateWorkspaceSlugError, WorkspaceNotFoundError
from app.models.identity import MembershipStatus, User, WorkspaceRole
from app.models.workspace import Workspace
from app.repositories.identity import MembershipRepository
from app.repositories.workspace import WorkspaceRepository
from app.schemas.workspace import WorkspaceCreate, WorkspaceUpdate
from app.vectorstore.weaviate import WeaviateRepository


class WorkspaceService:
    def __init__(
        self,
        session: AsyncSession,
        vector_store: WeaviateRepository | None = None,
    ) -> None:
        self._session = session
        self._repository = WorkspaceRepository(session)
        self._vector_store = vector_store

    async def create(self, payload: WorkspaceCreate, creator: User) -> Workspace:
        if await self._repository.get_by_slug(payload.slug):
            raise DuplicateWorkspaceSlugError(payload.slug)
        try:
            async with self._session.begin_nested():
                workspace = await self._repository.create(payload.model_dump())
                await MembershipRepository(self._session).create(
                    workspace_id=workspace.id,
                    user_id=creator.id,
                    role=WorkspaceRole.OWNER,
                    status=MembershipStatus.ACTIVE,
                    joined_at=workspace.created_at,
                )
            await self._session.commit()
            return workspace
        except IntegrityError as exception:
            await self._session.rollback()
            raise DuplicateWorkspaceSlugError(payload.slug) from exception

    async def get(self, workspace_id: UUID) -> Workspace:
        workspace = await self._repository.get_by_id(workspace_id)
        if workspace is None:
            raise WorkspaceNotFoundError
        return workspace

    async def list(
        self, user_id: UUID, *, limit: int, offset: int
    ) -> tuple[list[Workspace], int]:
        return await self._repository.list_for_user(
            user_id, limit=limit, offset=offset
        )

    async def update(self, workspace_id: UUID, payload: WorkspaceUpdate) -> Workspace:
        workspace = await self.get(workspace_id)
        values = payload.model_dump(exclude_unset=True)
        if not values:
            return workspace
        new_slug = values.get("slug")
        if isinstance(new_slug, str):
            existing = await self._repository.get_by_slug(new_slug)
            if existing is not None and existing.id != workspace_id:
                raise DuplicateWorkspaceSlugError(new_slug)
        try:
            workspace = await self._repository.update(workspace, values)
            await self._session.commit()
            return workspace
        except IntegrityError as exception:
            await self._session.rollback()
            raise DuplicateWorkspaceSlugError(str(new_slug)) from exception

    async def delete(self, workspace_id: UUID) -> None:
        workspace = await self.get(workspace_id)
        if self._vector_store:
            await self._vector_store.delete_workspace(workspace_id)
        await self._repository.delete(workspace)
        await self._session.commit()
