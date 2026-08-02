export interface EvaluationExample {
  example_id: string;
  category: string;
  status: string;
  failures_json: string[];
  latency_ms: number;
}

export interface EvaluationRun {
  id: string;
  run_type: string;
  dataset_version: string;
  git_commit: string | null;
  status: "pending" | "running" | "passed" | "failed" | "errored" | "cancelled";
  started_at: string | null;
  completed_at: string | null;
  total_examples: number;
  passed_examples: number;
  failed_examples: number;
  summary_metrics_json: Record<string, number>;
  threshold_results_json: Array<{
    metric: string;
    passed: boolean;
    severity: string;
    reason: string;
  }>;
  baseline_comparison_json: Record<string, unknown>;
  is_baseline: boolean;
  examples?: EvaluationExample[];
  created_at: string;
}

export interface EvaluationRunList {
  items: EvaluationRun[];
  total: number;
  limit: number;
  offset: number;
}
