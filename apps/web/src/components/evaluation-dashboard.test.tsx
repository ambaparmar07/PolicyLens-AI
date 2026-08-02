import { render, screen, waitFor } from "@testing-library/react";
import { expect, test, vi } from "vitest";

import { EvaluationDashboard } from "@/components/evaluation-dashboard";

vi.mock("@/lib/api", () => ({
  getEvaluationRuns: vi.fn().mockResolvedValue({
    items: [{
      id: "00000000-0000-0000-0000-000000000001",
      run_type: "full",
      dataset_version: "v1",
      git_commit: null,
      status: "passed",
      started_at: null,
      completed_at: null,
      total_examples: 60,
      passed_examples: 58,
      failed_examples: 2,
      summary_metrics_json: { "retrieval.hit_at_3": 0.95 },
      threshold_results_json: [],
      baseline_comparison_json: {},
      is_baseline: true,
      created_at: "2026-07-29T00:00:00Z",
    }],
    total: 1,
    limit: 20,
    offset: 0,
  }),
  runEvaluation: vi.fn(),
  setEvaluationBaseline: vi.fn(),
}));

test("shows guarded evaluation run history", async () => {
  render(<EvaluationDashboard workspaceId="workspace-1" />);
  await waitFor(() => expect(screen.getByText("RAG evaluation")).toBeInTheDocument());
  expect(screen.getByText("passed · baseline")).toBeInTheDocument();
  expect(screen.getByText("58/60")).toBeInTheDocument();
});
