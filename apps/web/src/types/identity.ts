export type WorkspaceRole = "owner" | "admin" | "member" | "viewer";
export type Permission =
  | "workspace.read"
  | "workspace.update"
  | "workspace.delete"
  | "workspace.manage_members"
  | "workspace.manage_settings"
  | "document.read"
  | "document.upload"
  | "document.update"
  | "document.delete"
  | "document.process"
  | "document.index"
  | "search.execute"
  | "answer.create"
  | "answer.read"
  | "conversation.create"
  | "conversation.read"
  | "conversation.update"
  | "conversation.delete"
  | "evaluation.read"
  | "evaluation.run"
  | "evaluation.set_baseline";

export interface CurrentMembership {
  id: string;
  workspace_id: string;
  workspace_name: string;
  workspace_slug: string;
  role: WorkspaceRole;
  status: string;
  permissions: Permission[];
  joined_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface UserSummary {
  id: string;
  email: string;
  display_name: string | null;
  avatar_url: string | null;
  status: "active" | "suspended" | "deleted";
}

export interface WorkspaceMember extends Omit<CurrentMembership, "workspace_name" | "workspace_slug"> {
  workspace_name: string | null;
  workspace_slug: string | null;
  user: UserSummary;
}

export interface MembershipList {
  items: WorkspaceMember[];
  total: number;
  limit: number;
  offset: number;
}

export interface WorkspaceInvitation {
  id: string;
  workspace_id: string;
  email: string;
  role: WorkspaceRole;
  status: "pending" | "accepted" | "revoked" | "expired";
  expires_at: string;
  accepted_at: string | null;
  created_at: string;
  updated_at: string;
  acceptance_url: string | null;
}

export interface InvitationList {
  items: WorkspaceInvitation[];
  total: number;
}

export interface CurrentUser {
  id: string;
  email: string;
  display_name: string | null;
  avatar_url: string | null;
  status: "active" | "suspended" | "deleted";
  memberships: CurrentMembership[];
  development_auth: boolean;
  created_at: string;
}
