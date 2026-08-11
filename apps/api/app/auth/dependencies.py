from __future__ import annotations

from collections.abc import Callable, Coroutine
from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends, Header, Request

from app.api.dependencies import DatabaseSession
from app.auth.models import AuthenticatedIdentity
from app.auth.permissions import Permission
from app.auth.providers import DevelopmentIdentityProvider, create_identity_provider
from app.core.config import Settings, get_settings
from app.core.exceptions import AuthenticationRequiredError, InvalidTokenError
from app.models.identity import User, WorkspaceMembership
from app.services.audit import AuditService
from app.services.authorization import AuthorizationService
from app.services.identity import UserService

ROUTE_PERMISSIONS: dict[str, Permission] = {
    "upload_document": Permission.DOCUMENT_UPLOAD,
    "create_document": Permission.DOCUMENT_UPLOAD,
    "list_documents": Permission.DOCUMENT_READ,
    "get_document": Permission.DOCUMENT_READ,
    "download_document": Permission.DOCUMENT_READ,
    "update_document": Permission.DOCUMENT_UPDATE,
    "delete_document": Permission.DOCUMENT_DELETE,
    "reprocess_document": Permission.DOCUMENT_PROCESS,
    "list_document_chunks": Permission.DOCUMENT_READ,
    "get_document_chunk": Permission.DOCUMENT_READ,
    "index_document": Permission.DOCUMENT_INDEX,
    "reindex_document": Permission.DOCUMENT_INDEX,
    "get_index_status": Permission.DOCUMENT_READ,
    "search": Permission.SEARCH_EXECUTE,
    "keyword_search": Permission.SEARCH_EXECUTE,
    "hybrid_search": Permission.SEARCH_EXECUTE,
    "semantic_search": Permission.SEARCH_EXECUTE,
    "debug_search": Permission.SEARCH_EXECUTE,
    "compare_search": Permission.SEARCH_EXECUTE,
    "answer_question": Permission.ANSWER_CREATE,
    "debug_answer": Permission.ANSWER_CREATE,
    "list_answers": Permission.ANSWER_READ,
    "get_answer": Permission.ANSWER_READ,
    "create_conversation": Permission.CONVERSATION_CREATE,
    "list_conversations": Permission.CONVERSATION_READ,
    "get_conversation": Permission.CONVERSATION_READ,
    "update_conversation": Permission.CONVERSATION_UPDATE,
    "delete_conversation": Permission.CONVERSATION_DELETE,
    "ask_conversation": Permission.CONVERSATION_CREATE,
    "debug_conversation": Permission.CONVERSATION_CREATE,
    "list_conversation_messages": Permission.CONVERSATION_READ,
    "list_active_document_jobs": Permission.DOCUMENT_READ,
    "get_document_job": Permission.DOCUMENT_READ,
    "list_document_jobs_history": Permission.DOCUMENT_READ,
    "retry_document_job": Permission.DOCUMENT_PROCESS,
    "cancel_document_job": Permission.DOCUMENT_PROCESS,
    "get_processing_stats": Permission.WORKSPACE_MANAGE_SETTINGS,
    "list_outbox_events": Permission.WORKSPACE_MANAGE_SETTINGS,
    "list_stale_jobs": Permission.WORKSPACE_MANAGE_SETTINGS,
    "list_dead_letters": Permission.WORKSPACE_MANAGE_SETTINGS,
    "recover_stale_jobs": Permission.WORKSPACE_MANAGE_SETTINGS,
    "retry_outbox_events": Permission.WORKSPACE_MANAGE_SETTINGS,
    "admin_reindex_document": Permission.DOCUMENT_INDEX,
    "list_document_versions": Permission.DOCUMENT_READ,
    "get_document_version": Permission.DOCUMENT_READ,
    "restore_document_version": Permission.DOCUMENT_PROCESS,
    "get_usage_analytics": Permission.WORKSPACE_MANAGE_SETTINGS,
    "get_search_analytics": Permission.WORKSPACE_MANAGE_SETTINGS,
    "get_document_analytics": Permission.WORKSPACE_MANAGE_SETTINGS,
    "get_model_analytics": Permission.WORKSPACE_MANAGE_SETTINGS,
    "export_audit_logs": Permission.WORKSPACE_MANAGE_SETTINGS,
    "export_analytics": Permission.WORKSPACE_MANAGE_SETTINGS,
}


SettingsDependency = Annotated[Settings, Depends(get_settings)]


async def get_current_identity(
    settings: SettingsDependency,
    authorization: Annotated[str | None, Header()] = None,
) -> AuthenticatedIdentity:
    if not authorization:
        if (
            not settings.auth_required
            and settings.environment.casefold() == "test"
            and settings.auth_provider == "development"
            and settings.auth_development_enabled
        ):
            return DevelopmentIdentityProvider.IDENTITIES["dev-owner"]
        raise AuthenticationRequiredError
    scheme, separator, token = authorization.partition(" ")
    if separator != " " or scheme.casefold() != "bearer" or not token:
        raise InvalidTokenError
    return await create_identity_provider(settings).validate_access_token(token)


async def get_current_user(
    identity: Annotated[AuthenticatedIdentity, Depends(get_current_identity)],
    session: DatabaseSession,
    settings: SettingsDependency,
) -> User:
    user = await UserService(session).synchronize(identity)
    await AuditService(session, settings).record(
        action="identity.synchronize",
        resource_type="user",
        resource_id=user.id,
        actor_user_id=user.id,
        outcome="success",
    )
    await session.commit()
    await session.refresh(user)
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_workspace_permission(
    permission: Permission,
) -> Callable[..., Coroutine[Any, Any, WorkspaceMembership]]:
    async def dependency(
        workspace_id: UUID,
        user: CurrentUser,
        session: DatabaseSession,
    ) -> WorkspaceMembership:
        return await AuthorizationService(session).require_permission(
            user, workspace_id, permission
        )

    return dependency


def require_workspace_owner() -> Callable[..., Coroutine[Any, Any, WorkspaceMembership]]:
    async def dependency(
        workspace_id: UUID,
        user: CurrentUser,
        session: DatabaseSession,
    ) -> WorkspaceMembership:
        return await AuthorizationService(session).require_workspace_owner(user, workspace_id)

    return dependency


def current_request_id(request: Request) -> str | None:
    value = request.headers.get("x-request-id")
    return value[:100] if value else None


async def authorize_workspace_route(
    request: Request,
    workspace_id: UUID,
    user: CurrentUser,
    session: DatabaseSession,
) -> WorkspaceMembership:
    route = request.scope.get("route")
    permission = ROUTE_PERMISSIONS.get(getattr(route, "name", ""))
    if permission is None:
        from app.core.exceptions import PermissionDeniedError

        raise PermissionDeniedError
    return await AuthorizationService(session).require_permission(user, workspace_id, permission)
