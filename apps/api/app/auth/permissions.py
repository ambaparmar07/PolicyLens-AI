from enum import StrEnum

from app.models.identity import WorkspaceRole


class Permission(StrEnum):
    WORKSPACE_READ = "workspace.read"
    WORKSPACE_UPDATE = "workspace.update"
    WORKSPACE_DELETE = "workspace.delete"
    WORKSPACE_MANAGE_MEMBERS = "workspace.manage_members"
    WORKSPACE_MANAGE_SETTINGS = "workspace.manage_settings"
    DOCUMENT_READ = "document.read"
    DOCUMENT_UPLOAD = "document.upload"
    DOCUMENT_UPDATE = "document.update"
    DOCUMENT_DELETE = "document.delete"
    DOCUMENT_PROCESS = "document.process"
    DOCUMENT_INDEX = "document.index"
    SEARCH_EXECUTE = "search.execute"
    ANSWER_CREATE = "answer.create"
    ANSWER_READ = "answer.read"
    CONVERSATION_CREATE = "conversation.create"
    CONVERSATION_READ = "conversation.read"
    CONVERSATION_UPDATE = "conversation.update"
    CONVERSATION_DELETE = "conversation.delete"
    EVALUATION_READ = "evaluation.read"
    EVALUATION_RUN = "evaluation.run"
    EVALUATION_SET_BASELINE = "evaluation.set_baseline"


VIEWER = {
    Permission.WORKSPACE_READ,
    Permission.DOCUMENT_READ,
    Permission.SEARCH_EXECUTE,
    Permission.ANSWER_READ,
    Permission.CONVERSATION_READ,
}
MEMBER = VIEWER | {
    Permission.DOCUMENT_UPLOAD,
    Permission.ANSWER_CREATE,
    Permission.CONVERSATION_CREATE,
    Permission.CONVERSATION_UPDATE,
    Permission.CONVERSATION_DELETE,
}
ADMIN = set(Permission) - {
    Permission.WORKSPACE_DELETE,
    Permission.EVALUATION_SET_BASELINE,
}
OWNER = set(Permission)

ROLE_PERMISSIONS: dict[WorkspaceRole, frozenset[Permission]] = {
    WorkspaceRole.VIEWER: frozenset(VIEWER),
    WorkspaceRole.MEMBER: frozenset(MEMBER),
    WorkspaceRole.ADMIN: frozenset(ADMIN),
    WorkspaceRole.OWNER: frozenset(OWNER),
}

ROLE_RANK: dict[WorkspaceRole, int] = {
    WorkspaceRole.VIEWER: 10,
    WorkspaceRole.MEMBER: 20,
    WorkspaceRole.ADMIN: 30,
    WorkspaceRole.OWNER: 40,
}


def permissions_for_role(role: WorkspaceRole) -> frozenset[Permission]:
    return ROLE_PERMISSIONS.get(role, frozenset())


def has_permission(role: WorkspaceRole, permission: Permission) -> bool:
    return permission in permissions_for_role(role)
