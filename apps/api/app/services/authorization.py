from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.permissions import Permission, has_permission
from app.core.exceptions import (
    MembershipSuspendedError,
    PermissionDeniedError,
    WorkspaceMembershipRequiredError,
)
from app.models.answer import AnswerRequest
from app.models.conversation import Conversation
from app.models.document import Document
from app.models.evaluation import EvaluationRun
from app.models.identity import (
    MembershipStatus,
    User,
    UserStatus,
    WorkspaceMembership,
    WorkspaceRole,
)
from app.repositories.identity import MembershipRepository


class AuthorizationService:
    def __init__(self, session: AsyncSession) -> None:
        self._memberships = MembershipRepository(session)

    async def require_workspace_member(
        self, user: User, workspace_id: UUID
    ) -> WorkspaceMembership:
        membership = await self._memberships.get(workspace_id, user.id)
        if membership is None or membership.status in {
            MembershipStatus.INVITED,
            MembershipStatus.REMOVED,
        }:
            raise WorkspaceMembershipRequiredError
        if membership.status == MembershipStatus.SUSPENDED:
            raise MembershipSuspendedError
        return membership

    @staticmethod
    def require_active_user(user: User) -> User:
        if user.status != UserStatus.ACTIVE:
            raise PermissionDeniedError
        return user

    async def require_permission(
        self, user: User, workspace_id: UUID, permission: Permission
    ) -> WorkspaceMembership:
        membership = await self.require_workspace_member(user, workspace_id)
        if not has_permission(membership.role, permission):
            raise PermissionDeniedError
        return membership

    async def require_any_permission(
        self, user: User, workspace_id: UUID, permissions: set[Permission]
    ) -> WorkspaceMembership:
        membership = await self.require_workspace_member(user, workspace_id)
        if not any(has_permission(membership.role, item) for item in permissions):
            raise PermissionDeniedError
        return membership

    async def require_workspace_owner(
        self, user: User, workspace_id: UUID
    ) -> WorkspaceMembership:
        membership = await self.require_workspace_member(user, workspace_id)
        if membership.role != WorkspaceRole.OWNER:
            raise PermissionDeniedError
        return membership

    @staticmethod
    def check_resource_workspace(
        resource_workspace_id: UUID, requested_workspace_id: UUID
    ) -> None:
        if resource_workspace_id != requested_workspace_id:
            raise WorkspaceMembershipRequiredError

    async def check_document_access(
        self,
        user: User,
        workspace_id: UUID,
        document: Document,
        permission: Permission = Permission.DOCUMENT_READ,
    ) -> WorkspaceMembership:
        membership = await self.require_permission(user, workspace_id, permission)
        self.check_resource_workspace(document.workspace_id, workspace_id)
        return membership

    async def check_conversation_access(
        self,
        user: User,
        workspace_id: UUID,
        conversation: Conversation,
        permission: Permission = Permission.CONVERSATION_READ,
        *,
        require_creator_for_member: bool = False,
    ) -> WorkspaceMembership:
        membership = await self.require_permission(user, workspace_id, permission)
        self.check_resource_workspace(conversation.workspace_id, workspace_id)
        if (
            require_creator_for_member
            and membership.role == WorkspaceRole.MEMBER
            and conversation.created_by_user_id != user.id
        ):
            raise PermissionDeniedError
        return membership

    async def check_answer_access(
        self,
        user: User,
        workspace_id: UUID,
        answer: AnswerRequest,
        permission: Permission = Permission.ANSWER_READ,
    ) -> WorkspaceMembership:
        membership = await self.require_permission(user, workspace_id, permission)
        self.check_resource_workspace(answer.workspace_id, workspace_id)
        return membership

    async def check_evaluation_access(
        self,
        user: User,
        workspace_id: UUID,
        evaluation: EvaluationRun,
        permission: Permission = Permission.EVALUATION_READ,
    ) -> WorkspaceMembership:
        membership = await self.require_permission(user, workspace_id, permission)
        if evaluation.workspace_id is None:
            raise WorkspaceMembershipRequiredError
        self.check_resource_workspace(evaluation.workspace_id, workspace_id)
        return membership
