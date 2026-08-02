import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AuthShell } from "@/components/auth-shell";
import { getCurrentUser, setAuthToken } from "@/lib/api";
import type { CurrentUser } from "@/types/identity";

const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace }) }));
vi.mock("@/lib/api", () => ({
  createWorkspace: vi.fn(),
  getAuthToken: vi.fn(() => "dev-viewer"),
  getCurrentUser: vi.fn(),
  setAuthToken: vi.fn(),
}));

const currentUser: CurrentUser = {
  id: "user-1",
  email: "viewer@example.com",
  display_name: "Test Viewer",
  avatar_url: null,
  status: "active" as const,
  development_auth: true,
  created_at: "2026-01-01T00:00:00Z",
  memberships: [
    {
      id: "membership-1",
      workspace_id: "workspace-1",
      workspace_name: "Policy Team",
      workspace_slug: "policy-team",
      role: "viewer" as const,
      status: "active",
      permissions: ["workspace.read", "document.read"],
      joined_at: "2026-01-01T00:00:00Z",
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    },
  ],
};

describe("AuthShell", () => {
  beforeEach(() => vi.clearAllMocks());

  it("loads an authenticated user and workspace role", async () => {
    vi.mocked(getCurrentUser).mockResolvedValue(currentUser);
    render(<AuthShell><div>Protected application</div></AuthShell>);
    expect(screen.getByText("Loading session...")).toBeInTheDocument();
    expect(await screen.findByText("Test Viewer")).toBeInTheDocument();
    expect(screen.getByText("viewer")).toBeInTheDocument();
    expect(screen.getByText("Protected application")).toBeInTheDocument();
  });

  it("clears the development session when signing out", async () => {
    vi.mocked(getCurrentUser).mockResolvedValue(currentUser);
    render(<AuthShell><div>Protected application</div></AuthShell>);
    fireEvent.click(await screen.findByRole("button", { name: "Sign out" }));
    await waitFor(() => expect(setAuthToken).toHaveBeenCalledWith(null));
    expect(replace).toHaveBeenCalledWith("/sign-in");
  });
});
