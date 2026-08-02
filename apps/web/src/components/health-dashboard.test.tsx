import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { HealthDashboard } from "./health-dashboard";

afterEach(() => vi.restoreAllMocks());

describe("HealthDashboard", () => {
  it("shows all healthy services returned by the API", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          api: "healthy",
          postgresql: "healthy",
          weaviate: "healthy",
          version: "0.1.0",
        }),
      }),
    );

    render(<HealthDashboard />);

    expect(screen.getByText("API connection")).toBeInTheDocument();
    expect(screen.getByText("PostgreSQL")).toBeInTheDocument();
    expect(screen.getByText("Weaviate")).toBeInTheDocument();
    expect(await screen.findByText("Application version 0.1.0")).toBeInTheDocument();
    expect(screen.getAllByText("healthy")).toHaveLength(3);
  });
});

