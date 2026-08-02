import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { InvitationAcceptance } from "@/components/invitation-acceptance";
import { acceptWorkspaceInvitation } from "@/lib/api";

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams("token=valid-development-token-1234567890"),
}));
vi.mock("@/lib/api", () => ({ acceptWorkspaceInvitation: vi.fn() }));

it("shows a structured invitation acceptance failure", async () => {
  vi.mocked(acceptWorkspaceInvitation).mockRejectedValue(new Error("Invitation has expired"));
  render(<InvitationAcceptance />);
  fireEvent.click(screen.getByRole("button", { name: "Accept invitation" }));
  expect(await screen.findByText("Invitation has expired")).toBeInTheDocument();
});
