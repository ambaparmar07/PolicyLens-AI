import { render, screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

import { WorkspaceAccessPanel } from "@/components/workspace-access-panel";
import { useAuth } from "@/components/auth-shell";
import { getWorkspaceInvitations, getWorkspaceMembers } from "@/lib/api";

vi.mock("@/components/auth-shell", () => ({ useAuth: vi.fn() }));
vi.mock("@/lib/api", () => ({
  createWorkspaceInvitation: vi.fn(),
  getWorkspaceInvitations: vi.fn(),
  getWorkspaceMembers: vi.fn(),
  removeWorkspaceMember: vi.fn(),
  revokeWorkspaceInvitation: vi.fn(),
  updateWorkspaceMember: vi.fn(),
}));

const user = {
  id: "owner-1",
  email: "owner@example.com",
  display_name: "Owner",
  avatar_url: null,
  status: "active" as const,
  memberships: [],
  development_auth: true,
  created_at: "2026-01-01T00:00:00Z",
};

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(getWorkspaceMembers).mockResolvedValue({ items: [], total: 0, limit: 100, offset: 0 });
  vi.mocked(getWorkspaceInvitations).mockResolvedValue({ items: [], total: 0 });
});

it("hides member-management controls from a viewer", () => {
  vi.mocked(useAuth).mockReturnValue({
    user,
    activeMembership: null,
    can: () => false,
    setActiveWorkspace: vi.fn(),
    signOut: vi.fn(),
    refreshSession: vi.fn(),
  });
  render(<WorkspaceAccessPanel workspaceId="workspace-1" />);
  expect(screen.queryByText("Workspace access")).not.toBeInTheDocument();
});

it("shows invitation controls to an authorized owner", async () => {
  vi.mocked(useAuth).mockReturnValue({
    user,
    activeMembership: null,
    can: (permission) => permission === "workspace.manage_members",
    setActiveWorkspace: vi.fn(),
    signOut: vi.fn(),
    refreshSession: vi.fn(),
  });
  render(<WorkspaceAccessPanel workspaceId="workspace-1" />);
  expect(await screen.findByText("Workspace access")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Invite" })).toBeInTheDocument();
});
